#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库查询层的回归测试。
Regression tests of the database query layer.
"""

import json

import pytest

from core import db, queries
from core.categories import SUMMARY_TABLE, summary_columns


def add_image(cursor, image_file, **values):
    """
    向表Summary中写入一条记录。
    Write one record into the Summary table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :param values: column values
    :return None:
    """
    queries.upsert_summary(cursor, image_file, values, md5="0" * 32)


def add_person_image(cursor, image_file, persons, date="2019-05-01"):
    """
    写入一条含有人物信息的记录。
    Write a record carrying person information.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :param persons: person names, list
    :param date: creation date, str
    :return None:
    """
    add_image(cursor, image_file, create_date=date,
              person=json.dumps(persons, ensure_ascii=False),
              image_name_person=json.dumps(["%s.jpg" % person
                                            for person in persons]),
              bbox=json.dumps([[1, 2, 3, 4]] * len(persons)),
              feature=json.dumps([[0.5]] * len(persons)))


class TestSchema(object):
    """
    表结构由类别注册表推导得出。
    The schema is derived from the category registry.
    """

    def test_every_registered_column_exists(self, cursor):
        columns = set(row[1] for row in
                      cursor.execute("PRAGMA table_info(Summary)"))
        assert columns == set(column.name for column in summary_columns())

    def test_sub_tables_exist(self, cursor):
        for table in ("Date", "Place", "People", "Thing"):
            assert db.table_exists(cursor, table)

    def test_missing_columns_are_added_to_an_existing_database(self, conn):
        conn.execute("ALTER TABLE Summary DROP COLUMN top5")
        conn.commit()
        db.ensure_schema(conn)
        columns = set(row[1] for row in
                      conn.execute("PRAGMA table_info(Summary)"))
        assert "top5" in columns

    def test_unknown_table_is_rejected(self):
        with pytest.raises(ValueError):
            db.check_table_name("Robert'); DROP TABLE Summary;--")

    def test_unknown_column_is_rejected(self):
        with pytest.raises(ValueError):
            db.check_column_name("person; DROP TABLE Summary")


class TestSubTableRecords(object):
    """
    子表只记录"已处理"，向其中写入整个字段字典曾经让每一次导入都失败。
    A sub table only records that an image was processed. Inserting the whole
    field dictionary into it used to break every import.
    """

    def test_marking_an_image_processed(self, cursor):
        queries.mark_image_processed(cursor, "Date", "/photos/a.jpg")
        assert queries.get_all_images_in_table(cursor, "Date") == ["/photos/a.jpg"]

    def test_marking_twice_is_harmless(self, cursor):
        queries.mark_image_processed(cursor, "Date", "/photos/a.jpg")
        queries.mark_image_processed(cursor, "Date", "/photos/a.jpg")
        assert queries.get_all_images_in_table(cursor, "Date") == ["/photos/a.jpg"]


class TestDateSearch(object):
    """
    日期区间应当包含起止日期本身。
    A date range has to include its own end points.
    """

    @pytest.fixture(autouse=True)
    def images(self, cursor):
        add_image(cursor, "/photos/a.jpg", create_date="2019-05-01")
        add_image(cursor, "/photos/b.jpg", create_date="2019-05-02")
        add_image(cursor, "/photos/c.jpg", create_date="2019-05-03")

    def test_single_day_range(self, cursor):
        assert queries.date_search(cursor, "2019-05-02", "2019-05-02") == \
            ["/photos/b.jpg"]

    def test_boundaries_are_included(self, cursor):
        assert queries.date_search(cursor, "2019-05-01", "2019-05-03") == \
            ["/photos/a.jpg", "/photos/b.jpg", "/photos/c.jpg"]

    def test_empty_result_is_a_list(self, cursor):
        assert queries.date_search(cursor, "2020-01-01", "2020-12-31") == []


class TestPeopleSearch(object):
    """
    人名保存为JSON列表，匹配时不能命中另一个人名的子串。
    Person names are stored as a JSON list and matching must not hit a
    substring of another name.
    """

    @pytest.fixture(autouse=True)
    def images(self, cursor):
        add_person_image(cursor, "/photos/bob.jpg", ["Bob"], "2019-05-01")
        add_person_image(cursor, "/photos/bobby.jpg", ["Bobby"], "2019-05-02")
        add_person_image(cursor, "/photos/both.jpg", ["Bob", "Bobby"], "2019-05-03")

    def test_name_is_not_matched_as_a_substring(self, cursor):
        assert queries.people_search(cursor, "Bob", "AND", None) == \
            ["/photos/bob.jpg", "/photos/both.jpg"]

    def test_and_requires_both_people(self, cursor):
        assert queries.people_search(cursor, "Bob", "AND", "Bobby") == \
            ["/photos/both.jpg"]

    def test_not_excludes_the_second_person(self, cursor):
        assert queries.people_search(cursor, "Bob", "NOT", "Bobby") == \
            ["/photos/bob.jpg"]

    def test_unknown_logic_operator(self, cursor):
        with pytest.raises(ValueError):
            queries.people_search(cursor, "Bob", "XOR", "Bobby")

    def test_wildcards_typed_by_the_user_are_escaped(self, cursor):
        assert queries.people_search(cursor, "%", "AND", None) == []


class TestAllSearch(object):
    """
    组合搜索曾经引用了并不存在的thing列。
    The combined search used to reference a "thing" column that never existed.
    """

    @pytest.fixture(autouse=True)
    def images(self, cursor):
        add_image(cursor, "/photos/a.jpg", create_date="2019-05-01",
                  province="Beijing", city="Beijing", district="Haidian",
                  person=json.dumps(["Alice"]), top5=json.dumps(["cat"]))
        add_image(cursor, "/photos/b.jpg", create_date="2019-06-01",
                  province="Beijing", city="Beijing", district="Chaoyang",
                  person=json.dumps(["Bob"]), top5=json.dumps(["dog"]))

    def test_searching_by_tag(self, cursor):
        assert queries.all_search(cursor, "2019-01-01", "2019-12-31", None,
                                  None, None, None, "cat") == ["/photos/a.jpg"]

    def test_combining_every_condition(self, cursor):
        assert queries.all_search(cursor, "2019-01-01", "2019-12-31", "Beijing",
                                  "Beijing", "Chaoyang", "Bob", "dog") == \
            ["/photos/b.jpg"]

    def test_empty_conditions_are_ignored(self, cursor):
        assert queries.all_search(cursor, "2019-01-01", "2019-12-31", "None",
                                  "", None, None, None) == \
            ["/photos/a.jpg", "/photos/b.jpg"]


class TestQuotesInValues(object):
    """
    含有单引号的路径和名称不能破坏SQL语句。
    A path or a name containing a single quote must not break a statement.
    """

    def test_image_file_with_a_quote(self, cursor):
        add_image(cursor, "/photos/it's here.jpg", create_date="2019-05-01",
                  image_name_date="it's here.jpg")
        assert queries.date_search(cursor, "2019-05-01", "2019-05-01") == \
            ["/photos/it's here.jpg"]
        queries.update_image(cursor, SUMMARY_TABLE, "/photos/it's here.jpg",
                             {"create_date": "2019-05-02"})
        assert queries.date_search(cursor, "2019-05-02", "2019-05-02") == \
            ["/photos/it's here.jpg"]

    def test_person_named_with_a_quote(self, cursor):
        add_person_image(cursor, "/photos/a.jpg", ["O'Brien"])
        assert queries.people_search(cursor, "O'Brien", "AND", None) == \
            ["/photos/a.jpg"]


class TestGrouping(object):
    """
    分组查询为分类首页提供子类及其封面图片。
    Grouping provides the subclasses and their cover images to the index page.
    """

    def test_grouping_by_date(self, cursor):
        add_image(cursor, "/photos/a.jpg", create_date="2019-05-01")
        add_image(cursor, "/photos/b.jpg", create_date="2019-05-01")
        add_image(cursor, "/photos/c.jpg", create_date="2019-05-02")
        assert queries.group_images(cursor, "Date") == [
            ("create_date", "2019-05-01", "/photos/a.jpg"),
            ("create_date", "2019-05-02", "/photos/c.jpg")]

    def test_grouping_by_place_is_hierarchical(self, cursor):
        add_image(cursor, "/photos/a.jpg", city="Beijing", district="Haidian")
        add_image(cursor, "/photos/b.jpg", city="Beijing", district="Chaoyang")
        add_image(cursor, "/photos/c.jpg", city="Shanghai", district="Pudong")
        assert queries.group_images(cursor, "Place") == [
            ("city", "Beijing", "/photos/a.jpg"),
            ("district", "Chaoyang", "/photos/b.jpg"),
            ("district", "Haidian", "/photos/a.jpg"),
            ("city", "Shanghai", "/photos/c.jpg"),
            ("district", "Pudong", "/photos/c.jpg")]

    def test_grouping_people_does_not_need_the_name_file(self, cursor, data_dir):
        # 人名从数据库中推导，不再依赖record/face_names.txt。
        # The names come from the database and no longer from face_names.txt.
        assert not (data_dir / "record" / "face_names.txt").exists()
        add_person_image(cursor, "/photos/a.jpg", ["Alice", "Bob"])
        add_person_image(cursor, "/photos/b.jpg", ["Alice"], "2019-05-02")
        assert queries.group_images(cursor, "People") == [
            ("person", "Alice", "/photos/a.jpg"),
            ("person", "Bob", "/photos/a.jpg")]

    def test_grouping_an_empty_database(self, cursor):
        for name in ("Date", "Place", "People", "Thing"):
            assert queries.group_images(cursor, name) == []


class TestSubclassMutation(object):
    """
    子类的重命名与单张图片的移除。
    Renaming a subclass and removing a single image from one.
    """

    def test_removing_an_image_keeps_the_other_columns_aligned(self, cursor):
        add_person_image(cursor, "/photos/a.jpg", ["Alice", "Bob"])
        queries.update_image(cursor, SUMMARY_TABLE, "/photos/a.jpg", {
            "bbox": json.dumps([[1, 1, 1, 1], [2, 2, 2, 2]]),
            "feature": json.dumps([[0.1], [0.2]])})

        link = queries.remove_image_from_subclass(cursor, "People", "Alice",
                                                  "/photos/a.jpg")
        assert link == "Alice.jpg"
        values = queries._query_columns(cursor, "/photos/a.jpg",
                                        ["person", "image_name_person",
                                         "bbox", "feature"])
        assert json.loads(values["person"]) == ["Bob"]
        assert json.loads(values["image_name_person"]) == ["Bob.jpg"]
        # 原代码在同步这两列时重复查询了链接列，把它们覆盖成了链接名。
        # The original code re-read the link column here and overwrote both of
        # these with link names.
        assert json.loads(values["bbox"]) == [[2, 2, 2, 2]]
        assert json.loads(values["feature"]) == [[0.2]]

    def test_removing_the_last_person_clears_the_columns(self, cursor):
        add_person_image(cursor, "/photos/a.jpg", ["Alice"])
        queries.remove_image_from_subclass(cursor, "People", "Alice",
                                           "/photos/a.jpg")
        values = queries._query_columns(cursor, "/photos/a.jpg", ["person"])
        assert values["person"] is None

    def test_removing_an_unrelated_person_is_a_no_op(self, cursor):
        add_person_image(cursor, "/photos/a.jpg", ["Alice"])
        assert queries.remove_image_from_subclass(cursor, "People", "Carol",
                                                  "/photos/a.jpg") is None

    def test_renaming_a_person(self, cursor):
        add_person_image(cursor, "/photos/a.jpg", ["Alice", "Bob"])
        add_person_image(cursor, "/photos/b.jpg", ["Bob"], "2019-05-02")
        assert queries.rename_subclass(cursor, "People", "person", "Bob",
                                       "Robert") == 2
        assert queries.people_search(cursor, "Robert", "AND", None) == \
            ["/photos/a.jpg", "/photos/b.jpg"]
        assert queries.people_search(cursor, "Bob", "AND", None) == []

    def test_renaming_a_place(self, cursor):
        add_image(cursor, "/photos/a.jpg", city="Beijing", district="Haidian")
        queries.rename_subclass(cursor, "Place", "district", "Haidian",
                                "HaiDian")
        assert queries.query_subclass(cursor, "district", "HaiDian") == \
            ["/photos/a.jpg"]
        # 城市名必须保持不变：主分组列曾经被错误地用于所有层级。
        # The city must stay untouched; the primary group column used to be
        # applied to every level.
        assert queries.query_subclass(cursor, "city", "Beijing") == \
            ["/photos/a.jpg"]

    def test_renaming_with_a_column_of_another_category(self, cursor):
        with pytest.raises(ValueError):
            queries.rename_subclass(cursor, "Place", "person", "a", "b")


class TestImageLinks(object):
    """
    链接路径完全由类别注册表推导。
    Link paths are derived entirely from the category registry.
    """

    def test_links_of_every_category(self, cursor):
        add_image(cursor, "/photos/a.jpg",
                  create_date="2019-05-01", image_name_date="a.jpg",
                  create_week="2019-04-29to2019-05-05", image_name_week="a.jpg",
                  province="Beijing", city="Beijing", district="Haidian",
                  image_name_address="a.jpg",
                  person=json.dumps(["Alice"]),
                  image_name_person=json.dumps(["a.jpg"]))
        assert queries.query_image_links(cursor, "/photos/a.jpg") == [
            "Date/2019-05-01/a.jpg",
            "Week/2019-04-29to2019-05-05/a.jpg",
            "Place/Beijing/Beijing/Haidian/a.jpg",
            "People/Alice/a.jpg"]

    def test_a_failed_link_is_skipped(self, cursor):
        add_image(cursor, "/photos/a.jpg", person=json.dumps(["Alice", "Bob"]),
                  image_name_person=json.dumps(["a.jpg", None]))
        assert queries.query_image_links(cursor, "/photos/a.jpg") == \
            ["People/Alice/a.jpg"]

    def test_links_of_an_unknown_image(self, cursor):
        assert queries.query_image_links(cursor, "/photos/missing.jpg") == []
