#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
图片工具函数的回归测试。
Regression tests of the image utility helpers.
"""

import os

import numpy as np
import pytest
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from core import config
from utils import common_utils, date_utils, face_utils, gps_utils, thing_utils

from .conftest import make_image


def image_with_exif(path, date=None, gps=None):
    """
    生成带有EXIF信息的图片。
    Create an image carrying EXIF information.

    :param path: file path, str/pathlib.Path
    :param date: value of DateTimeOriginal, str/None
    :param gps: gps sub ifd values, dict/None
    :return: the file path, str
    """
    image = Image.new("RGB", (16, 16), (1, 2, 3))
    exif = image.getexif()
    if date is not None:
        exif.get_ifd(0x8769)[36867] = date
    if gps is not None:
        exif.get_ifd(0x8825).update(gps)
    return make_image(path, exif=exif)


class TestImageFormat(object):
    """
    图片格式检测不再依赖已被移除的imghdr模块。
    Format sniffing no longer relies on the removed ``imghdr`` module.
    """

    def test_recognising_a_jpeg(self, tmp_path):
        assert common_utils.image_format(make_image(tmp_path / "a.jpg")) == "jpeg"

    def test_a_text_file_is_not_an_image(self, tmp_path):
        text_file = tmp_path / "notes.txt"
        text_file.write_text("hello", encoding="utf-8")
        assert common_utils.image_format(str(text_file)) is None
        assert not common_utils.is_image(str(text_file))

    def test_a_missing_file_is_not_an_image(self, tmp_path):
        assert not common_utils.is_image(str(tmp_path / "gone.jpg"))

    def test_traversal_finds_images_only(self, photo_dir):
        found = common_utils.get_all_images(str(photo_dir))
        assert len(found) == 3
        assert all(name.endswith(".jpg") for name in found)


class TestNaming(object):
    """
    重命名与去重命名。
    Renaming and finding a free name.
    """

    def test_random_rename_is_zero_padded(self):
        # 原格式"%4d"使用空格补齐，生成的文件名中会出现空格。
        # The original "%4d" padded with spaces and put them into file names.
        for _attempt in range(50):
            name = common_utils.random_rename("IMG.jpg")
            assert " " not in name
            assert name.startswith("IMG_") and name.endswith(".jpg")
            assert len(name) == len("IMG_0000.jpg")

    def test_a_free_name_is_kept(self, tmp_path):
        path, name = common_utils.unique_image_path(str(tmp_path), "a.jpg")
        assert name == "a.jpg"
        assert path == os.path.join(str(tmp_path), "a.jpg")

    def test_a_taken_name_is_replaced(self, tmp_path):
        make_image(tmp_path / "a.jpg")
        _path, name = common_utils.unique_image_path(str(tmp_path), "a.jpg")
        assert name != "a.jpg"

    def test_a_broken_symlink_still_counts_as_taken(self, tmp_path):
        # os.path.exists对失效的软链接返回False，会导致创建链接时抛出FileExistsError。
        # os.path.exists returns False for a broken symlink, which would make
        # creating the link raise FileExistsError.
        os.symlink(str(tmp_path / "gone.jpg"), str(tmp_path / "a.jpg"))
        _path, name = common_utils.unique_image_path(str(tmp_path), "a.jpg")
        assert name != "a.jpg"


class TestChecksum(object):
    """
    md5计算。
    Computing an md5.
    """

    def test_checksum_is_stable(self, tmp_path):
        image = make_image(tmp_path / "a.jpg")
        assert common_utils.calculate_md5(image) == common_utils.calculate_md5(image)

    def test_different_images_differ(self, tmp_path):
        first = make_image(tmp_path / "a.jpg", (0, 0, 0))
        second = make_image(tmp_path / "b.jpg", (255, 255, 255))
        assert common_utils.calculate_md5(first) != common_utils.calculate_md5(second)


class TestLinks(object):
    """
    图片链接的建立。
    Creating an image link.
    """

    def test_symlink_uses_an_absolute_target(self, tmp_path, monkeypatch):
        image = make_image(tmp_path / "src" / "a.jpg")
        link = str(tmp_path / "out" / "date" / "a.jpg")
        common_utils.build_image_link(image, link, "softlink")
        assert os.path.isabs(os.readlink(link))
        # 相对链接在从其他目录打开时会失效。
        # A relative link breaks when opened from another directory.
        monkeypatch.chdir(tmp_path / "src")
        assert os.path.exists(link)

    def test_copy_creates_a_real_file(self, tmp_path):
        image = make_image(tmp_path / "a.jpg")
        link = str(tmp_path / "out" / "a.jpg")
        common_utils.build_image_link(image, link, "copy")
        assert os.path.isfile(link) and not os.path.islink(link)

    def test_unknown_method(self, tmp_path):
        image = make_image(tmp_path / "a.jpg")
        with pytest.raises(ValueError):
            common_utils.build_image_link(image, str(tmp_path / "b.jpg"), "teleport")


class TestApiKeyFile(object):
    """
    密钥文件的读写。
    Reading and writing the key file.
    """

    def test_a_missing_file_gives_an_empty_dict(self, tmp_path):
        assert common_utils.load_api_key(str(tmp_path / "gone.txt")) == {}

    def test_round_trip(self, tmp_path):
        key_file = str(tmp_path / "key.txt")
        common_utils.save_api_key(key_file, "KEY", "SECRET")
        assert common_utils.load_api_key(key_file) == {"api_key": "KEY",
                                                       "secret_key": "SECRET"}

    def test_blank_lines_and_colons_in_values(self, tmp_path):
        key_file = tmp_path / "key.txt"
        key_file.write_text("\napi_key: a:b:c \n\n# comment\nsecret_key:s\n",
                            encoding="utf-8")
        assert common_utils.load_api_key(str(key_file)) == {"api_key": "a:b:c",
                                                            "secret_key": "s"}

    def test_placeholders_are_not_valid(self):
        assert not common_utils.api_key_is_valid({"api_key": "{your api key}",
                                                  "secret_key": "s"})
        assert common_utils.api_key_is_valid({"api_key": "k", "secret_key": "s"})


class TestDates(object):
    """
    拍摄日期与所在周的计算。
    Computing the creation date and its week.
    """

    def test_exif_date_is_preferred(self, tmp_path):
        image = image_with_exif(tmp_path / "a.jpg", date="2012:03:04 05:06:07")
        assert date_utils.get_time_stamp(image) == "2012-03-04"

    def test_file_time_is_the_fallback(self, tmp_path):
        image = make_image(tmp_path / "a.jpg")
        assert len(date_utils.get_time_stamp(image)) == len("2019-05-01")

    def test_a_malformed_exif_date_falls_back(self, tmp_path):
        image = image_with_exif(tmp_path / "a.jpg", date="not a date")
        assert len(date_utils.get_time_stamp(image)) == len("2019-05-01")

    @pytest.mark.parametrize("date,week", [
        ("2010-01-01", "2009-12-28to2010-01-03"),
        ("2019-05-15", "2019-05-13to2019-05-19"),
        ("2019-05-13", "2019-05-13to2019-05-19"),
        ("2019-05-19", "2019-05-13to2019-05-19"),
    ])
    def test_week_of_a_date(self, date, week):
        assert date_utils.date2week_date(date) == week


class TestGps(object):
    """
    GPS坐标的解析。
    Parsing GPS coordinates.
    """

    @staticmethod
    def gps_block(latitude_ref, longitude_ref):
        return {1: latitude_ref,
                2: (IFDRational(33, 1), IFDRational(52, 1), IFDRational(3000, 100)),
                3: longitude_ref,
                4: (IFDRational(151, 1), IFDRational(12, 1), IFDRational(4000, 100)),
                6: IFDRational(100, 1)}

    def test_northern_and_eastern_hemisphere(self, tmp_path):
        image = image_with_exif(tmp_path / "a.jpg", gps=self.gps_block("N", "E"))
        info = gps_utils.get_gps_info(image)
        assert info["GPSLatitude"] == pytest.approx(33.875)
        assert info["GPSLongitude"] == pytest.approx(151.2111111)
        assert info["GPSAltitude"] == pytest.approx(100.0)

    def test_southern_and_western_hemisphere(self, tmp_path):
        # 原代码忽略了S/W标记，南半球的照片会被定位到北半球。
        # The original code ignored the S/W marker and located southern photos
        # in the northern hemisphere.
        image = image_with_exif(tmp_path / "a.jpg", gps=self.gps_block("S", "W"))
        info = gps_utils.get_gps_info(image)
        assert info["GPSLatitude"] == pytest.approx(-33.875)
        assert info["GPSLongitude"] == pytest.approx(-151.2111111)

    def test_an_image_without_gps(self, tmp_path):
        assert gps_utils.get_gps_info(make_image(tmp_path / "a.jpg")) is None

    def test_an_incomplete_gps_block(self, tmp_path):
        image = image_with_exif(tmp_path / "a.jpg", gps={1: "N"})
        assert gps_utils.get_gps_info(image) is None

    def test_overseas_addresses_are_normalised(self):
        address = gps_utils.transform_address_format(
            {"nation": "Australia", "ad_level_1": "New South Wales"})
        assert address["province"] == "Australia"
        assert address["city"] == "New South Wales"
        assert address["district"] == "Unknown"

    def test_key_self_test_without_a_key_file(self, data_dir):
        assert gps_utils.gps_test() == gps_utils.TEST_NO_KEY_FILE

    def test_key_self_test_with_placeholders(self, data_dir):
        config.KEY_FILE.write_text("api_key:{k}\nsecret_key:{s}\n",
                                   encoding="utf-8")
        assert gps_utils.gps_test() == gps_utils.TEST_BAD_KEY_FORMAT


class TestFaceRecords(object):
    """
    人脸记录的读写与聚类，不需要dlib。
    Reading, writing and clustering face records, none of which needs dlib.
    """

    def test_missing_record_files_are_empty(self, data_dir):
        assert face_utils.load_feature_centers() is None
        assert face_utils.load_face_names() == []
        assert face_utils.load_face_numbers() == []

    def test_a_single_person_stays_two_dimensional(self, data_dir):
        # 原代码用np.loadtxt读取单行csv会得到一维数组，之后的索引全部出错。
        # np.loadtxt returns a 1-D array for a single row, which broke every
        # later index.
        face_utils.save_feature_centers(np.zeros((1, face_utils.FEATURE_DIM)))
        assert face_utils.load_feature_centers().shape == \
            (1, face_utils.FEATURE_DIM)

    def test_names_survive_a_round_trip(self, data_dir):
        face_utils.save_face_names(["MrNobody", "张三"])
        assert face_utils.load_face_names() == ["MrNobody", "张三"]

    def test_adding_and_deleting_a_person(self, data_dir):
        centers, numbers, names = face_utils.init_feature_center()
        feature = np.full(face_utils.FEATURE_DIM, 0.01)
        centers, numbers, names = face_utils.add_feature_center(
            centers, numbers, names, feature)
        assert names == ["MrNobody", "Person_0001"]
        assert centers.shape == (2, face_utils.FEATURE_DIM)
        centers, numbers, names = face_utils.delete_feature_center(
            centers, numbers, names, 1)
        assert names == ["MrNobody"]

    def test_knn_finds_a_close_feature(self, data_dir):
        centers, _numbers, _names = face_utils.init_feature_center()
        feature = np.full(face_utils.FEATURE_DIM, 0.01)
        centers, numbers, names = face_utils.add_feature_center(
            centers, [0], ["MrNobody"], feature)
        assert face_utils.KNN_search(centers, feature) == (True, 1)

    def test_knn_rejects_a_distant_feature(self, data_dir):
        centers, numbers, names = face_utils.init_feature_center()
        centers, numbers, names = face_utils.add_feature_center(
            centers, numbers, names, np.full(face_utils.FEATURE_DIM, 0.01))
        found, index = face_utils.KNN_search(
            centers, np.full(face_utils.FEATURE_DIM, 0.5))
        assert (found, index) == (False, None)

    def test_updating_a_placeholder_does_not_divide_by_zero(self):
        feature = np.full(face_utils.FEATURE_DIM, 0.2)
        center = face_utils.update_feature_center(
            np.zeros(face_utils.FEATURE_DIM), 0, feature)
        assert np.allclose(center, feature)

    def test_updating_an_average(self):
        center = face_utils.update_feature_center(np.zeros(2), 1, np.array([2.0, 4.0]))
        assert np.allclose(center, [1.0, 2.0])

    def test_face_angle_of_vertically_aligned_eyes(self):
        # 原实现在两眼横坐标相同时除以零并返回None。
        # The original divided by zero and returned None in this case.
        assert face_utils._calculate_face_angle([0, 0], [0, 10]) == \
            pytest.approx(90.0)

    def test_a_missing_dlib_model_is_reported_clearly(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "MODEL_DIR", tmp_path)
        monkeypatch.setattr(face_utils, "_models", {})
        pytest.importorskip("dlib")
        with pytest.raises(FileNotFoundError):
            face_utils._load_model("landmark_predictor")


class TestThingNames(object):
    """
    标签名称的读写曾经是两个空函数。
    Reading and writing tag names used to be two empty functions.
    """

    def test_round_trip(self, data_dir):
        assert thing_utils.load_thing_names() == []
        thing_utils.save_thing_names(["cat", "dog"])
        assert thing_utils.load_thing_names() == ["cat", "dog"]

    def test_renaming_a_tag(self, data_dir):
        thing_utils.save_thing_names(["cat", "dog"])
        assert common_utils.change_text_name("Thing", "dog", "puppy")
        assert thing_utils.load_thing_names() == ["cat", "puppy"]

    def test_renaming_an_unknown_tag_is_reported(self, data_dir):
        thing_utils.save_thing_names(["cat"])
        assert not common_utils.change_text_name("Thing", "dog", "puppy")


class TestDirectoryRename(object):
    """
    子类目录的重命名。
    Renaming the directory of a subclass.
    """

    def test_renaming_an_existing_directory(self, data_dir):
        (config.OUTPUT_DIR / "People" / "Bob").mkdir(parents=True)
        assert common_utils.change_dir_name("People", "Bob", "Robert")
        assert (config.OUTPUT_DIR / "People" / "Robert").is_dir()

    def test_renaming_a_missing_directory_is_reported(self, data_dir):
        # 原代码直接调用os.rename，目录不存在时会让界面崩溃。
        # The original called os.rename directly and crashed the UI when the
        # directory was missing.
        assert not common_utils.change_dir_name("People", "Bob", "Robert")

    def test_an_existing_target_is_not_overwritten(self, data_dir):
        (config.OUTPUT_DIR / "People" / "Bob").mkdir(parents=True)
        (config.OUTPUT_DIR / "People" / "Robert").mkdir(parents=True)
        assert not common_utils.change_dir_name("People", "Bob", "Robert")
