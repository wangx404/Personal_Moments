#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
类别注册表的测试。
Tests of the category registry.

本文件同时充当"如何增加一个新类别"的可执行文档：注册一个类别之后，表结构、分组查询、
子类查询和链接管理都会自动支持它，其余代码一行都不需要改。
This file doubles as executable documentation of how to add a category: once a
category is registered, the schema, the grouping query, the subclass query and
the link bookkeeping all support it without another line of code changing.
"""

import json

import pytest

from core import categories, db, queries
from core.categories import Category, Column, LinkSpec
from sorting.pipelines import SortPipeline

from .conftest import make_image

# 一个虚构的类别：按拍摄相机整理照片。
# A made up category: sort photos by the camera that took them.
CAMERA = Category(
    name="Camera",
    group_columns=("camera_model",),
    summary_columns=(Column("camera_model", "nvarchar"),
                     Column("image_name_camera", "nvarchar")),
    links=(LinkSpec("Camera", ("camera_model",), "image_name_camera"),),
    renamable=True,
)


@pytest.fixture
def registry_with_camera(monkeypatch):
    """
    临时向注册表中加入相机类别。
    Temporarily add the camera category to the registry.

    只需要改动CATEGORIES这一处声明：表名、列名和查询都是在使用时从它推导出来的。
    Only the single ``CATEGORIES`` declaration has to change; the table names,
    the columns and the queries are all derived from it when they are used.

    :param monkeypatch: pytest patching helper
    :return: the added category, Category
    """
    monkeypatch.setattr(categories, "CATEGORIES",
                        categories.CATEGORIES + (CAMERA,))
    return CAMERA


class TestRegistry(object):
    """
    注册表本身的基本性质。
    Basic properties of the registry itself.
    """

    def test_every_category_has_a_unique_name(self):
        names = [category.name for category in categories.CATEGORIES]
        assert len(names) == len(set(names))

    def test_summary_columns_are_unique(self):
        names = [column.name for column in categories.summary_columns()]
        assert len(names) == len(set(names))

    def test_group_columns_belong_to_their_category(self):
        for category in categories.CATEGORIES:
            owned = set(column.name for column in category.summary_columns)
            assert set(category.group_columns) <= owned

    def test_link_columns_belong_to_their_category(self):
        for category in categories.CATEGORIES:
            owned = set(column.name for column in category.summary_columns)
            for link in category.links:
                assert link.link_column in owned
                assert set(link.path_columns) <= owned

    def test_only_multi_valued_columns_use_like_matching(self):
        assert categories.column_is_multi_valued("person")
        assert categories.column_is_multi_valued("top5")
        assert not categories.column_is_multi_valued("create_date")
        assert not categories.column_is_multi_valued("city")

    def test_an_unknown_category(self):
        with pytest.raises(KeyError):
            categories.get_category("Nope")


class TestAddingACategory(object):
    """
    注册一个新类别之后，各个环节都应该自动支持它。
    Every layer has to support a newly registered category on its own.
    """

    def test_the_table_and_the_columns_are_created(self, registry_with_camera,
                                                   data_dir):
        conn = db.connect()
        cursor = conn.cursor()
        assert db.table_exists(cursor, "Camera")
        columns = set(row[1] for row in cursor.execute("PRAGMA table_info(Summary)"))
        assert {"camera_model", "image_name_camera"} <= columns
        conn.close()

    def test_an_existing_database_is_upgraded(self, data_dir, monkeypatch):
        # 先用原注册表建库，再注册新类别并重新打开。
        # Create the database with the original registry, then register the new
        # category and open it again.
        db.connect().close()
        monkeypatch.setattr(categories, "CATEGORIES",
                            categories.CATEGORIES + (CAMERA,))
        conn = db.connect()
        columns = set(row[1] for row in
                      conn.execute("PRAGMA table_info(Summary)"))
        assert {"camera_model", "image_name_camera"} <= columns
        conn.close()

    def test_grouping_and_querying_the_new_category(self, registry_with_camera,
                                                    data_dir):
        conn = db.connect()
        cursor = conn.cursor()
        queries.upsert_summary(cursor, "/photos/a.jpg",
                               {"create_date": "2019-05-01",
                                "camera_model": "Pixel", 
                                "image_name_camera": "a.jpg"}, md5="0" * 32)
        queries.upsert_summary(cursor, "/photos/b.jpg",
                               {"create_date": "2019-05-02",
                                "camera_model": "Leica",
                                "image_name_camera": "b.jpg"}, md5="1" * 32)
        conn.commit()

        assert queries.group_images(cursor, CAMERA) == [
            ("camera_model", "Leica", "/photos/b.jpg"),
            ("camera_model", "Pixel", "/photos/a.jpg")]
        assert queries.query_subclass(cursor, "camera_model", "Pixel") == \
            ["/photos/a.jpg"]
        assert "Camera/Pixel/a.jpg" in queries.query_image_links(cursor,
                                                                 "/photos/a.jpg")
        queries.rename_subclass(cursor, "Camera", "camera_model", "Pixel",
                                "Pixel 8")
        assert queries.query_subclass(cursor, "camera_model", "Pixel 8") == \
            ["/photos/a.jpg"]
        conn.close()

    def test_a_pipeline_for_the_new_category(self, registry_with_camera,
                                             data_dir, tmp_path):
        class CameraPipeline(SortPipeline):
            """按相机型号整理。Sort by camera model."""

            category_name = "Camera"

            def process_image(self, image_file):
                model = "Pixel" if "one" in image_file else "Leica"
                return {"camera_model": model,
                        "image_name_camera": self.create_link(
                            image_file, "Camera", [model])}

        photos = tmp_path / "photos"
        make_image(photos / "one.jpg")
        make_image(photos / "two.jpg")

        assert CameraPipeline(str(photos)).run() == 2
        conn = db.connect()
        cursor = conn.cursor()
        assert len(queries.get_all_images_in_table(cursor, "Camera")) == 2
        assert [value for _column, value, _cover
                in queries.group_images(cursor, CAMERA)] == ["Leica", "Pixel"]
        conn.close()

        from core import config
        created = sorted(str(path.relative_to(config.OUTPUT_DIR))
                         for path in config.OUTPUT_DIR.rglob("*")
                         if path.is_symlink())
        assert created == ["Camera/Leica/two.jpg", "Camera/Pixel/one.jpg"]


class TestMultiValuedCategory(object):
    """
    以JSON列表保存的类别同样只需要一条声明。
    A category stored as a JSON list also needs only one declaration.
    """

    def test_a_multi_valued_category_matches_whole_elements(self, data_dir):
        conn = db.connect()
        cursor = conn.cursor()
        queries.upsert_summary(cursor, "/photos/a.jpg",
                               {"top5": json.dumps(["cat"]),
                                "image_name_thing": json.dumps(["a.jpg"])},
                               md5="0" * 32)
        queries.upsert_summary(cursor, "/photos/b.jpg",
                               {"top5": json.dumps(["caterpillar"]),
                                "image_name_thing": json.dumps(["b.jpg"])},
                               md5="1" * 32)
        conn.commit()
        assert queries.thing_search(cursor, "cat") == ["/photos/a.jpg"]
        assert queries.query_image_links(cursor, "/photos/a.jpg") == \
            ["Thing/cat/a.jpg"]
        conn.close()
