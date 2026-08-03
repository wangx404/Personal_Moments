#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Tue May 14 14:58:44 2019
@author: wangxin

图片整理流程。
Image sorting pipelines.

原实现中四个流程各自是一个QThread子类，遍历图片、去重、写库、发送进度和错误处理的
代码被复制了四遍，而且流程与Qt绑死，无法在命令行或者测试中使用。这里把公共部分提取
到SortPipeline中，每个流程只需要实现"处理一张图片"，并且完全不依赖Qt。
In the original implementation each of the four pipelines was a QThread
subclass and the code for traversing images, skipping processed ones, writing
to the database, reporting progress and handling errors was copied four times.
The pipelines were also tied to Qt and could not be used from a command line or
a test. The shared part now lives in ``SortPipeline`` and every pipeline only
has to say how a single image is processed, without depending on Qt.
"""

import json
import logging
import os
import time

from core import config
from core import db
from core.categories import get_category
from core.queries import (delete_image_everywhere, get_all_images_in_table,
                          mark_image_processed, query_image_links,
                          upsert_summary)
from utils.common_utils import (api_key_is_valid, build_image_link,
                                calculate_md5, get_all_images, load_api_key,
                                remove_processed_image, unique_image_path)
from utils.date_utils import date2week_date, get_time_stamp
from utils.gps_utils import get_address_from_gps, get_gps_info

logger = logging.getLogger(__name__)


class TransientError(Exception):
    """
    可以重试的错误，例如网络故障。
    An error worth retrying, such as a network failure.

    抛出该异常的图片不会被标记为已处理，因此下一次导入时会重新尝试；而返回None表示
    这张图片本来就没有对应的信息（例如照片中没有人脸），无需再次处理。
    An image whose processing raises this is not marked as processed, so the
    next import retries it. Returning None instead means the image genuinely has
    no information for this category (no face in the photo, for instance) and
    does not have to be looked at again.
    """


class SortPipeline(object):
    """
    所有整理流程的公共部分。
    The part every sorting pipeline has in common.
    """

    # 子类需要覆盖的类别名称。
    # Category name, overridden by every subclass.
    category_name = None

    def __init__(self, input_dir, output_dir=None, database=None,
                 link_method=None):
        """
        :param input_dir: directory holding the images to import, str
        :param output_dir: directory receiving the image links, str/None
        :param database: database file, str/None
        :param link_method: one of utils.common_utils.LINK_METHODS, str/None
        """
        self.input_dir = input_dir
        self.output_dir = str(output_dir if output_dir is not None
                              else config.OUTPUT_DIR)
        self.database = database
        self.link_method = link_method

    @property
    def category(self):
        """
        当前流程对应的类别。
        The category this pipeline sorts by.

        :return: category, Category
        """
        return get_category(self.category_name)

    def create_link(self, image_file, root, path_parts):
        """
        在输出目录中为图片建立链接，并返回最终使用的文件名。
        Create a link for an image in the output directory and return the file
        name that ended up being used.

        :param image_file: source image file, str
        :param root: top level directory under the output directory, str
        :param path_parts: sub directories under the root, list of str
        :return: name of the created link, str
        """
        directory = os.path.join(self.output_dir, root, *path_parts)
        os.makedirs(directory, exist_ok=True)
        link_path, link_name = unique_image_path(directory,
                                                 os.path.basename(image_file))
        build_image_link(image_file, link_path, self.link_method)
        return link_name

    def prepare(self, cursor):
        """
        在遍历图片之前执行的准备工作。
        Preparation carried out before the images are traversed.

        :param cursor: cursor of database, sqlite3.Cursor
        :return None:
        """

    def finish(self, cursor):
        """
        在所有图片处理完成之后执行的收尾工作。
        Clean up carried out after every image has been processed.

        :param cursor: cursor of database, sqlite3.Cursor
        :return None:
        """

    def process_image(self, image_file):
        """
        处理一张图片，返回需要写入表Summary的字段。
        Process a single image and return the fields to write into Summary.

        :param image_file: image file, str
        :return: column values, dict/None
        """
        raise NotImplementedError

    def pending_images(self, cursor):
        """
        获取尚未被该类别处理过的图片。
        Get the images this category has not processed yet.

        :param cursor: cursor of database, sqlite3.Cursor
        :return: image files, list
        """
        image_list = get_all_images(self.input_dir)
        processed = get_all_images_in_table(cursor, self.category_name)
        return remove_processed_image(image_list, processed)

    def run(self, progress=None, should_stop=None):
        """
        执行整理流程。
        Run the sorting pipeline.

        :param progress: callback receiving a percentage, callable/None
        :param should_stop: callback telling whether to stop early, callable/None
        :return: number of images that produced a record, int
        """
        if not self.input_dir or not os.path.isdir(self.input_dir):
            raise ValueError("Input directory %r does not exist." % self.input_dir)

        recorded = 0
        with db.connection(self.database) as conn:
            cursor = conn.cursor()
            self.prepare(cursor)
            image_list = self.pending_images(cursor)
            total = len(image_list)
            logger.info("%s: %d image(s) to process.", self.category_name, total)

            for index, image_file in enumerate(image_list, start=1):
                if should_stop is not None and should_stop():
                    logger.info("%s: stopped after %d image(s).",
                                self.category_name, index - 1)
                    break
                if self._process_one(cursor, image_file):
                    recorded += 1
                conn.commit()
                self._report(progress, index, total)

            if total == 0:
                # 没有图片需要处理时循环不会执行，但进度条仍应走到100%。
                # The loop does not run for an empty directory, yet the
                # progress bar should still reach 100%.
                self._report(progress, 1, 1)
            self.finish(cursor)
        logger.info("%s: %d image(s) recorded.", self.category_name, recorded)
        return recorded

    def _process_one(self, cursor, image_file):
        """
        处理并记录一张图片。
        Process a single image and record the result.

        :param cursor: cursor of database, sqlite3.Cursor
        :param image_file: image file, str
        :return: whether a record was written, bool
        """
        try:
            values = self.process_image(image_file)
        except TransientError as error:
            logger.warning("%s: %s will be retried later (%s)",
                           self.category_name, image_file, error)
            return False
        except Exception:
            # 单张图片的失败不应该中断整个导入过程。
            # One broken image must not abort the whole import.
            logger.exception("%s: failed to process %s",
                             self.category_name, image_file)
            return False

        if values is None:
            # 该图片没有此类别的信息，标记为已处理，避免下次重复计算。
            # The image carries no information for this category. Marking it
            # processed avoids recomputing it on every later import.
            mark_image_processed(cursor, self.category_name, image_file)
            return False

        upsert_summary(cursor, image_file, values, md5=calculate_md5(image_file))
        mark_image_processed(cursor, self.category_name, image_file)
        logger.info("%s: processed %s", self.category_name, image_file)
        return True

    @staticmethod
    def _report(progress, index, total):
        """
        上报处理进度。
        Report the progress of the pipeline.

        :param progress: callback receiving a percentage, callable/None
        :param index: index of the processed image, int
        :param total: total number of images, int
        :return None:
        """
        if progress is None:
            return
        # 原代码在循环内部计算百分比，图片数为0时不会执行，但也永远不会到达100%。
        # The original computed the percentage inside the loop, which never ran
        # for an empty directory and so never reached 100%.
        progress(int(index / max(total, 1) * 100))


class DatePipeline(SortPipeline):
    """
    根据拍摄日期以及日期所在周整理图片。
    Sort images by their creation date and by the week that date belongs to.
    """

    category_name = "Date"

    def process_image(self, image_file):
        """
        读取拍摄日期，在日期目录和周目录中建立链接。
        Read the creation date and create links in the date and week
        directories.

        :param image_file: image file, str
        :return: column values, dict
        """
        date = get_time_stamp(image_file)
        week = date2week_date(date)
        return {
            "create_date": date,
            "image_name_date": self.create_link(image_file, "Date", [date]),
            "create_week": week,
            "image_name_week": self.create_link(image_file, "Week", [week]),
        }


class PlacePipeline(SortPipeline):
    """
    根据拍摄地点整理图片。
    Sort images by the place they were taken.
    """

    category_name = "Place"

    def __init__(self, input_dir, output_dir=None, database=None,
                 link_method=None, key_file=None):
        """
        :param key_file: txt file holding the Tencent API keys, str/None
        """
        super(PlacePipeline, self).__init__(input_dir, output_dir, database,
                                            link_method)
        self.key_file = key_file if key_file is not None else config.KEY_FILE
        self.api_key = None
        self.secret_key = None
        self._last_request = 0.0

    def prepare(self, cursor):
        """
        加载并校验API密钥。
        Load and validate the API keys.

        :param cursor: cursor of database, sqlite3.Cursor
        :return None:
        :raises ValueError: when no usable key is configured
        """
        api_key_dict = load_api_key(self.key_file)
        if not api_key_is_valid(api_key_dict):
            # 原代码在密钥缺失时直接return，线程静默结束，界面上的进度条永远停在0%。
            # The original returned silently when the key was missing, so the
            # worker ended without a word and the progress bar stayed at 0%.
            raise ValueError(
                "No usable Tencent API key in %s. Set one on the Setting page "
                "before sorting by place." % self.key_file)
        self.api_key = api_key_dict["api_key"]
        self.secret_key = api_key_dict["secret_key"]

    def _throttle(self):
        """
        限制API的调用频率（个人开发者QPS=5）。
        Throttle the API calls; personal developers are limited to 5 per second.

        :return None:
        """
        elapsed = time.time() - self._last_request
        if 0 < elapsed < config.GEOCODER_MIN_INTERVAL:
            time.sleep(config.GEOCODER_MIN_INTERVAL - elapsed)
        self._last_request = time.time()

    def process_image(self, image_file):
        """
        读取GPS信息，解析地址并在地址目录中建立链接。
        Read the GPS information, resolve the address and create a link in the
        matching directory.

        :param image_file: image file, str
        :return: column values, dict/None
        """
        gps_info = get_gps_info(image_file)
        if gps_info is None:
            return None

        self._throttle()
        address = get_address_from_gps(gps_info, self.api_key, self.secret_key)
        if address is None:
            # 地址解析失败可能只是网络问题，留待下次重试。
            # A failed lookup may just be a network hiccup, so retry later.
            raise TransientError("address lookup failed")

        # 地址中的字段可能缺失，此处补齐目录名，避免建立出层级错乱的路径。
        # Fields of the address can be missing; filling them in keeps the
        # directory hierarchy consistent.
        parts = [address.get(field) or "Unknown"
                 for field in ("province", "city", "district")]
        values = dict(address)
        values["gps_latitude_d"] = gps_info["GPSLatitudeRef"]
        values["gps_latitude"] = gps_info["GPSLatitude"]
        values["gps_longitude_d"] = gps_info["GPSLongitudeRef"]
        values["gps_longitude"] = gps_info["GPSLongitude"]
        values["image_name_address"] = self.create_link(image_file, "Place", parts)
        return values


class PeoplePipeline(SortPipeline):
    """
    根据照片中的人脸整理图片。
    Sort images by the faces they contain.
    """

    category_name = "People"

    def __init__(self, input_dir, output_dir=None, database=None,
                 link_method=None, method=None, dist_threshold=None):
        """
        :param method: face detection method, str/None
        :param dist_threshold: face clustering distance threshold, float/None
        """
        super(PeoplePipeline, self).__init__(input_dir, output_dir, database,
                                             link_method)
        self.method = method or config.FACE_DETECT_METHOD
        self.dist_threshold = (dist_threshold if dist_threshold is not None
                               else config.FACE_DISTANCE_THRESHOLD)
        self.feature_centers = None
        self.face_numbers = None
        self.face_names = None

    def prepare(self, cursor):
        """
        加载人脸特征矩阵、图片计数和人名。
        Load the face feature matrix, the image counts and the names.

        :param cursor: cursor of database, sqlite3.Cursor
        :return None:
        """
        from utils.face_utils import (init_feature_center, load_face_names,
                                      load_face_numbers, load_feature_centers)

        self.feature_centers = load_feature_centers()
        if self.feature_centers is None:
            (self.feature_centers, self.face_numbers,
             self.face_names) = init_feature_center()
            return
        self.face_numbers = load_face_numbers()
        self.face_names = load_face_names()
        self._check_face_records()

    def _check_face_records(self):
        """
        校验人脸记录的三个文件是否一致。
        Check that the three face record files agree with each other.

        :return None:
        :raises ValueError: when the records have different lengths
        """
        rows = len(self.feature_centers)
        if len(self.face_numbers) == rows and len(self.face_names) == rows:
            return
        raise ValueError(
            "Face records are inconsistent: %d feature center(s), %d count(s) "
            "and %d name(s). Delete them from the record directory to start "
            "over." % (rows, len(self.face_numbers), len(self.face_names)))

    def finish(self, cursor):
        """
        保存更新后的人脸记录。
        Save the updated face records.

        :param cursor: cursor of database, sqlite3.Cursor
        :return None:
        """
        from utils.face_utils import (save_face_names, save_face_numbers,
                                      save_feature_centers)

        if self.feature_centers is None:
            return
        save_feature_centers(self.feature_centers)
        save_face_numbers(self.face_numbers)
        save_face_names(self.face_names)

    def _assign(self, feature):
        """
        为一张人脸找到归属的人名，必要时新建一个人。
        Find the person a face belongs to, creating a new one when needed.

        :param feature: face feature, numpy.ndarray
        :return: person name, str
        """
        from utils.face_utils import (KNN_search, add_feature_center,
                                      update_feature_center)

        found, index = KNN_search(self.feature_centers, feature,
                                  self.dist_threshold)
        if not found:
            (self.feature_centers, self.face_numbers,
             self.face_names) = add_feature_center(
                 self.feature_centers, self.face_numbers, self.face_names,
                 feature)
            return self.face_names[-1]

        self.feature_centers[index] = update_feature_center(
            self.feature_centers[index], self.face_numbers[index], feature)
        self.face_numbers[index] += 1
        return self.face_names[index]

    def process_image(self, image_file):
        """
        检测人脸、计算特征、为每张人脸建立链接。
        Detect the faces, compute their features and create a link per person.

        :param image_file: image file, str
        :return: column values, dict/None
        """
        from utils.face_utils import get_face_features

        result = get_face_features(image_file, self.method)
        if result is None:
            return None
        bboxs, features = result

        persons = [self._assign(feature) for feature in features]
        image_name_persons = []
        for person in persons:
            try:
                image_name_persons.append(
                    self.create_link(image_file, "People", [person]))
            except Exception as error:
                logger.warning("Cannot link %s into %s: %s",
                               image_file, person, error)
                image_name_persons.append(None)

        return {
            "bbox": json.dumps(bboxs),
            "feature": json.dumps([list(map(float, feature))
                                   for feature in features]),
            "person": json.dumps(persons, ensure_ascii=False),
            "image_name_person": json.dumps(image_name_persons,
                                            ensure_ascii=False),
        }


class ThingPipeline(SortPipeline):
    """
    根据物品标签整理图片。该功能尚未实现。
    Sort images by thing tags. This is not implemented yet.
    """

    category_name = "Thing"

    def run(self, progress=None, should_stop=None):
        """
        提示该功能尚未实现。
        Report that the feature does not exist yet.

        :param progress: callback receiving a percentage, callable/None
        :param should_stop: callback telling whether to stop early, callable/None
        :return: always 0, int
        """
        logger.warning("Sorting by thing is not implemented yet: there is no "
                       "classification model to run.")
        self._report(progress, 1, 1)
        return 0

    def process_image(self, image_file):
        """
        :param image_file: image file, str
        :return: always None
        """
        return None


class IntegrityCheckPipeline(object):
    """
    检查数据库中记录的原始图片是否仍然存在，删除失效的记录和链接。
    Check that the source images recorded in the database still exist, removing
    stale records and links.
    """

    category_name = "Check"

    def __init__(self, output_dir=None, database=None):
        """
        :param output_dir: directory holding the image links, str/None
        :param database: database file, str/None
        """
        self.output_dir = str(output_dir if output_dir is not None
                              else config.OUTPUT_DIR)
        self.database = database

    def run(self, progress=None, should_stop=None):
        """
        执行检查。
        Run the check.

        原实现从不调用conn.commit()，因此所有删除操作在连接关闭时都被丢弃了。
        The original implementation never called ``conn.commit()``, so every
        deletion was discarded when the connection was closed.

        :param progress: callback receiving a percentage, callable/None
        :param should_stop: callback telling whether to stop early, callable/None
        :return: number of removed images, int
        """
        removed = 0
        with db.connection(self.database) as conn:
            cursor = conn.cursor()
            image_list = sorted(get_all_images_in_table(cursor, "Summary"))
            total = len(image_list)
            for index, image_file in enumerate(image_list, start=1):
                if should_stop is not None and should_stop():
                    break
                if not os.path.exists(image_file):
                    self._remove(cursor, image_file)
                    removed += 1
                    conn.commit()
                SortPipeline._report(progress, index, total)
            if total == 0:
                SortPipeline._report(progress, 1, 1)
        logger.info("Checked %d image(s), removed %d stale record(s).",
                    len(image_list), removed)
        return removed

    def _remove(self, cursor, image_file):
        """
        删除一张图片的所有链接和数据库记录。
        Delete every link and database record of one image.

        :param cursor: cursor of database, sqlite3.Cursor
        :param image_file: image file, str
        :return None:
        """
        for image_link in query_image_links(cursor, image_file):
            link_path = os.path.join(self.output_dir, image_link)
            try:
                os.remove(link_path)
            except OSError as error:
                logger.warning("Cannot remove %s: %s", link_path, error)
        delete_image_everywhere(cursor, image_file)
        logger.info("Removed stale records of %s", image_file)


# 类别名称到流程的映射，界面和命令行都从这里取用。
# Mapping from a category name to its pipeline, used by both the GUI and the
# command line.
PIPELINES = {
    "Date": DatePipeline,
    "Place": PlacePipeline,
    "People": PeoplePipeline,
    "Thing": ThingPipeline,
}


def get_pipeline(category_name):
    """
    获取类别对应的整理流程。
    Get the pipeline of a category.

    :param category_name: category name, str
    :return: pipeline class, type
    :raises KeyError: when no pipeline is registered for that category
    """
    try:
        return PIPELINES[category_name]
    except KeyError:
        raise KeyError("No sorting pipeline registered for category %r"
                       % category_name)
