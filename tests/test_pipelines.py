#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
整理流程的端到端测试。
End to end tests of the sorting pipelines.
"""

import json
import os

import pytest

from core import config, db, queries
from sorting import DatePipeline, IntegrityCheckPipeline, TransientError
from sorting.pipelines import PlacePipeline, SortPipeline

from .conftest import make_image


def links_under(root):
    """
    列出输出目录中的所有链接。
    List every link in the output directory.

    :param root: output directory, pathlib.Path
    :return: relative link paths, list
    """
    return sorted(str(path.relative_to(root)) for path in root.rglob("*")
                  if path.is_symlink() or path.is_file())


class TestDatePipeline(object):
    """
    按日期整理。原代码在写入子表时会抛出OperationalError，导入功能完全不可用。
    Sorting by date. The original code raised an OperationalError while writing
    the sub table, so importing never worked at all.
    """

    def test_every_image_is_recorded(self, data_dir, photo_dir):
        recorded = DatePipeline(str(photo_dir)).run()
        assert recorded == 3
        with db.connection() as conn:
            cursor = conn.cursor()
            assert len(queries.get_all_images_in_table(cursor, "Summary")) == 3
            assert len(queries.get_all_images_in_table(cursor, "Date")) == 3

    def test_links_are_created_in_both_roots(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        created = links_under(config.OUTPUT_DIR)
        assert len(created) == 6
        assert sum(1 for link in created if link.startswith("Date/")) == 3
        assert sum(1 for link in created if link.startswith("Week/")) == 3

    def test_a_second_run_processes_nothing(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        assert DatePipeline(str(photo_dir)).run() == 0
        assert len(links_under(config.OUTPUT_DIR)) == 6

    def test_a_new_image_is_picked_up(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        make_image(photo_dir / "later.jpg")
        assert DatePipeline(str(photo_dir)).run() == 1

    def test_progress_reaches_one_hundred(self, data_dir, photo_dir):
        reported = []
        DatePipeline(str(photo_dir)).run(progress=reported.append)
        assert reported[-1] == 100

    def test_progress_of_an_empty_folder(self, data_dir, tmp_path):
        empty = tmp_path / "empty"
        empty.mkdir()
        reported = []
        assert DatePipeline(str(empty)).run(progress=reported.append) == 0
        assert reported == [100]

    def test_images_with_the_same_name_do_not_clash(self, data_dir, tmp_path):
        photos = tmp_path / "photos"
        make_image(photos / "first" / "a.jpg")
        make_image(photos / "second" / "a.jpg")
        assert DatePipeline(str(photos)).run() == 2
        assert len(links_under(config.OUTPUT_DIR)) == 4

    def test_a_missing_input_directory_is_reported(self, data_dir, tmp_path):
        with pytest.raises(ValueError):
            DatePipeline(str(tmp_path / "gone")).run()

    def test_one_broken_image_does_not_abort_the_run(self, data_dir, photo_dir,
                                                     monkeypatch):
        original = DatePipeline.process_image
        calls = {"count": 0}

        def flaky(self, image_file):
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("boom")
            return original(self, image_file)

        monkeypatch.setattr(DatePipeline, "process_image", flaky)
        assert DatePipeline(str(photo_dir)).run() == 2

    def test_stopping_early(self, data_dir, photo_dir):
        pipeline = DatePipeline(str(photo_dir))
        state = {"calls": 0}

        def should_stop():
            state["calls"] += 1
            return state["calls"] > 2

        assert pipeline.run(should_stop=should_stop) == 2


class TestSkipping(object):
    """
    没有对应信息的图片会被标记为已处理，避免每次导入都重新计算。
    An image with no information for a category is marked as processed so it is
    not recomputed on every later import.
    """

    class NothingPipeline(SortPipeline):
        category_name = "People"

        def process_image(self, image_file):
            return None

    class FlakyPipeline(SortPipeline):
        category_name = "People"

        def process_image(self, image_file):
            raise TransientError("network down")

    def test_a_deterministic_skip_is_remembered(self, data_dir, photo_dir):
        self.NothingPipeline(str(photo_dir)).run()
        with db.connection() as conn:
            assert len(queries.get_all_images_in_table(conn.cursor(),
                                                       "People")) == 3

    def test_a_transient_failure_is_retried(self, data_dir, photo_dir):
        self.FlakyPipeline(str(photo_dir)).run()
        with db.connection() as conn:
            assert queries.get_all_images_in_table(conn.cursor(), "People") == []


class TestPlacePipeline(object):
    """
    按地点整理需要可用的API密钥。
    Sorting by place needs a usable API key.
    """

    def test_a_missing_key_is_reported(self, data_dir, photo_dir):
        # 原代码在密钥缺失时静默返回，进度条停在0%且没有任何提示。
        # The original returned silently, leaving the progress bar at 0% with
        # no explanation.
        with pytest.raises(ValueError, match="API key"):
            PlacePipeline(str(photo_dir)).run()

    def test_an_image_without_gps_is_skipped(self, data_dir, photo_dir,
                                             monkeypatch):
        config.KEY_FILE.write_text("api_key:k\nsecret_key:s\n", encoding="utf-8")
        monkeypatch.setattr("sorting.pipelines.get_gps_info", lambda path: None)
        assert PlacePipeline(str(photo_dir)).run() == 0

    def test_a_failed_lookup_is_retried_later(self, data_dir, photo_dir,
                                              monkeypatch):
        config.KEY_FILE.write_text("api_key:k\nsecret_key:s\n", encoding="utf-8")
        monkeypatch.setattr("sorting.pipelines.get_gps_info",
                            lambda path: {"GPSLatitude": 1.0, "GPSLongitude": 2.0,
                                          "GPSLatitudeRef": "N",
                                          "GPSLongitudeRef": "E"})
        monkeypatch.setattr("sorting.pipelines.get_address_from_gps",
                            lambda *args, **kwargs: None)
        assert PlacePipeline(str(photo_dir)).run() == 0
        with db.connection() as conn:
            assert queries.get_all_images_in_table(conn.cursor(), "Place") == []

    def test_a_resolved_address_is_recorded(self, data_dir, photo_dir, monkeypatch):
        config.KEY_FILE.write_text("api_key:k\nsecret_key:s\n", encoding="utf-8")
        monkeypatch.setattr("sorting.pipelines.get_gps_info",
                            lambda path: {"GPSLatitude": 39.9, "GPSLongitude": 116.3,
                                          "GPSLatitudeRef": "N",
                                          "GPSLongitudeRef": "E"})
        monkeypatch.setattr("sorting.pipelines.get_address_from_gps",
                            lambda *args, **kwargs: {
                                "nation": "中国", "province": "北京市",
                                "city": "北京市", "district": "海淀区",
                                "street": None, "street_number": None})
        assert PlacePipeline(str(photo_dir)).run() == 3
        with db.connection() as conn:
            groups = queries.group_images(conn.cursor(), "Place")
        assert [value for _column, value, _cover in groups] == ["北京市", "海淀区"]
        assert any(link.startswith("Place/北京市/北京市/海淀区/")
                   for link in links_under(config.OUTPUT_DIR))

    def test_a_partial_address_still_builds_a_path(self, data_dir, photo_dir,
                                                   monkeypatch):
        config.KEY_FILE.write_text("api_key:k\nsecret_key:s\n", encoding="utf-8")
        monkeypatch.setattr("sorting.pipelines.get_gps_info",
                            lambda path: {"GPSLatitude": 1.0, "GPSLongitude": 2.0,
                                          "GPSLatitudeRef": "N",
                                          "GPSLongitudeRef": "E"})
        monkeypatch.setattr("sorting.pipelines.get_address_from_gps",
                            lambda *args, **kwargs: {"nation": "海外",
                                                     "province": "Australia",
                                                     "city": None,
                                                     "district": None,
                                                     "street": None,
                                                     "street_number": None})
        assert PlacePipeline(str(photo_dir)).run() == 3
        assert any(link.startswith("Place/Australia/Unknown/Unknown/")
                   for link in links_under(config.OUTPUT_DIR))


class TestIntegrityCheck(object):
    """
    失效记录的清理。原实现从不提交事务，删除结果全部丢失。
    Cleaning up stale records. The original never committed, so every deletion
    was lost.
    """

    def test_a_deleted_source_image_is_cleaned_up(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        os.remove(str(photo_dir / "one.jpg"))

        assert IntegrityCheckPipeline().run() == 1
        with db.connection() as conn:
            cursor = conn.cursor()
            remaining = queries.get_all_images_in_table(cursor, "Summary")
            assert len(remaining) == 2
            assert all("one.jpg" not in image for image in remaining)
            assert len(queries.get_all_images_in_table(cursor, "Date")) == 2
        assert len(links_under(config.OUTPUT_DIR)) == 4

    def test_nothing_is_removed_when_every_image_exists(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        assert IntegrityCheckPipeline().run() == 0
        assert len(links_under(config.OUTPUT_DIR)) == 6

    def test_an_already_missing_link_does_not_abort(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir)).run()
        os.remove(str(photo_dir / "one.jpg"))
        for link in config.OUTPUT_DIR.rglob("one.jpg"):
            os.remove(str(link))
        assert IntegrityCheckPipeline().run() == 1


class TestPeoplePipelineRecords(object):
    """
    人脸记录的一致性检查，不需要dlib。
    Consistency checks of the face records, which do not need dlib.
    """

    def test_inconsistent_records_are_reported(self, data_dir, photo_dir):
        from sorting.pipelines import PeoplePipeline
        from utils import face_utils
        import numpy as np

        face_utils.save_feature_centers(np.zeros((2, face_utils.FEATURE_DIM)))
        face_utils.save_face_numbers([0])
        face_utils.save_face_names(["MrNobody"])
        with pytest.raises(ValueError, match="inconsistent"):
            PeoplePipeline(str(photo_dir)).run()


class TestLinkMethods(object):
    """
    不同的链接建立方式。
    The different ways of placing an image into the output directory.
    """

    def test_copying_instead_of_linking(self, data_dir, photo_dir):
        DatePipeline(str(photo_dir), link_method="copy").run()
        for path in config.OUTPUT_DIR.rglob("*.jpg"):
            assert path.is_file() and not path.is_symlink()
