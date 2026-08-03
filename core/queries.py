#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库查询与修改。
Database queries and mutations.

本模块中的所有SQL都使用占位符传参：原代码通过字符串拼接构造查询语句，包含单引号的
文件名或者人名会直接破坏语句（甚至可以注入SQL）。表名和列名无法使用占位符，因此在
拼接前会先经过白名单校验。
Every SQL statement in this module passes its values as parameters. The
original code built queries with string concatenation, so a file name or a
person name containing a single quote broke the statement (and could inject
SQL). Table and column names cannot be parameterised, so they are validated
against a white list before being interpolated.
"""

import json
import logging
import os

from . import categories as registry
from .categories import SUMMARY_TABLE
from .db import check_column_name, check_table_name

logger = logging.getLogger(__name__)

# LIKE语句中的转义字符。
# Escape character used in LIKE patterns.
LIKE_ESCAPE = "\\"


def _escape_like(value):
    """
    转义LIKE模式中的特殊字符，否则用户输入的%或_会被当作通配符。
    Escape the special characters of a LIKE pattern; otherwise a ``%`` or ``_``
    typed by the user would act as a wildcard.

    :param value: raw value, str
    :return: escaped value, str
    """
    value = value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
    value = value.replace("%", LIKE_ESCAPE + "%")
    value = value.replace("_", LIKE_ESCAPE + "_")
    return value


def contains_pattern(value):
    """
    构造模糊匹配的LIKE模式。
    Build a LIKE pattern for a substring match.

    :param value: raw value, str
    :return: like pattern, str
    """
    return "%" + _escape_like(value) + "%"


def json_element_pattern(value):
    """
    构造匹配JSON列表元素的LIKE模式。
    Build a LIKE pattern that matches one element of a JSON list.

    人名和标签以JSON列表的形式保存，例如["Alice", "Bob"]。原代码直接用'%Bob%'匹配，
    因此"Bob"也会匹配到"Bobby"。这里连同JSON的引号一起匹配，避免误命中。
    Person names and tags are stored as JSON lists such as ``["Alice", "Bob"]``.
    The original code matched with ``'%Bob%'``, so "Bob" also matched "Bobby".
    Matching the surrounding JSON quotes as well avoids those false hits.

    :param value: element value, str
    :return: like pattern, str
    """
    # json.dumps会正确转义引号和反斜杠，去掉首尾引号后即为JSON中的表示形式。
    # json.dumps escapes quotes and backslashes correctly; stripping the outer
    # quotes leaves the representation used inside the list.
    encoded = json.dumps(value, ensure_ascii=False)
    return "%" + _escape_like(encoded) + "%"


def _match_clause(column, value):
    """
    根据列的类型生成匹配条件。
    Build a matching condition according to the type of the column.

    :param column: column name, str
    :param value: value to match, str
    :return: sql fragment (already including its ESCAPE clause) and the
        matching parameter, (str, str)
    """
    check_column_name(column)
    if registry.column_is_multi_valued(column):
        return ("%s LIKE ? ESCAPE '%s'" % (column, LIKE_ESCAPE),
                json_element_pattern(value))
    return ("%s = ?" % column, value)


def _rows_to_list(rows):
    """
    将单列查询结果转化为普通列表。
    Turn the result of a single column query into a plain list.

    :param rows: query result, list of tuple
    :return: values, list
    """
    return [row[0] for row in rows]


def is_empty_value(value):
    """
    判断界面传入的字段是否为空（None/"None"/""）。
    Tell whether a field coming from the UI is empty (None/"None"/"").

    :param value: field value, str/None
    :return: whether the field is empty, bool
    """
    return value in (None, "None", "")


def sort_query_result(result):
    """
    将None转化为"None"并排序，以便在下拉框中显示。
    Turn None into "None" and sort, so the values can be shown in a combo box.

    :param result: origin query result, list
    :return: transformed and sorted result, list
    """
    return sorted("None" if element is None else element for element in result)


# 地点下拉框的级联查询。
# Cascading queries behind the place combo boxes.
def get_provinces(cursor):
    """
    获取所有省份的名称。
    Get all province names.

    :param cursor: cursor of database, sqlite3.Cursor
    :return: province names, list
    """
    rows = cursor.execute(
        "SELECT DISTINCT province FROM Summary WHERE province IS NOT NULL").fetchall()
    return _rows_to_list(rows)


def get_cities(cursor, province):
    """
    获取给定省份下辖的城市名称。
    Get the city names of a given province.

    :param cursor: cursor of database, sqlite3.Cursor
    :param province: province name, str
    :return: city names, list
    """
    rows = cursor.execute(
        "SELECT DISTINCT city FROM Summary WHERE province = ? AND city IS NOT NULL",
        (province,)).fetchall()
    return _rows_to_list(rows)


def get_districts(cursor, city):
    """
    获取给定城市下辖的城区名称。
    Get the district names of a given city.

    :param cursor: cursor of database, sqlite3.Cursor
    :param city: city name, str
    :return: district names, list
    """
    rows = cursor.execute(
        "SELECT DISTINCT district FROM Summary WHERE city = ? AND district IS NOT NULL",
        (city,)).fetchall()
    return _rows_to_list(rows)


# 各类搜索函数。所有函数都返回图片文件列表，没有结果时返回空列表。
# Searching functions. They all return a list of image files, empty when
# nothing matches. The original code returned None in that case, which forced
# every caller to special case it.
def date_search(cursor, start_date, end_date):
    """
    根据给定的日期范围搜索图片文件。
    Search image files within a date range.

    区间包含起止日期本身：原代码使用严格大于/小于，因此搜索单独一天永远没有结果。
    The range includes both end points. The original code used a strict
    comparison, so searching for a single day never returned anything.

    :param cursor: cursor of database, sqlite3.Cursor
    :param start_date: start date in format of "YYYY-MM-DD", str
    :param end_date: end date in format of "YYYY-MM-DD", str
    :return: image file list, list
    """
    rows = cursor.execute(
        "SELECT image_file FROM Summary "
        "WHERE create_date >= DATE(?) AND create_date <= DATE(?) "
        "ORDER BY create_date", (start_date, end_date)).fetchall()
    return _rows_to_list(rows)


def place_search(cursor, province, city, district):
    """
    根据给定的地点名搜索图片文件。
    Search image files by province/city/district name.

    :param cursor: cursor of database, sqlite3.Cursor
    :param province: province name, str/None
    :param city: city name, str/None
    :param district: district name, str/None
    :return: image file list, list
    """
    conditions = ["province IS NOT NULL"]
    parameters = []
    for column, value in (("province", province), ("city", city),
                          ("district", district)):
        if is_empty_value(value):
            break
        conditions.append("%s = ?" % column)
        parameters.append(value)
    sql = ("SELECT image_file FROM Summary WHERE %s ORDER BY create_date"
           % " AND ".join(conditions))
    return _rows_to_list(cursor.execute(sql, tuple(parameters)).fetchall())


def people_search(cursor, p1, logic, p2):
    """
    根据给定的人名搜索图片文件。
    Search image files by person name.

    :param cursor: cursor of database, sqlite3.Cursor
    :param p1: first person name, str
    :param logic: searching logic ("AND"/"OR"/"NOT"), str
    :param p2: second person name, str/None
    :return: image file list, list
    :raises ValueError: when the logic operator is unknown
    """
    sql = "SELECT image_file FROM Summary WHERE person LIKE ? ESCAPE '%s'" % LIKE_ESCAPE
    parameters = [json_element_pattern(p1)]
    if not is_empty_value(p2):
        operators = {"AND": "AND person LIKE ?", "OR": "OR person LIKE ?",
                     "NOT": "AND person NOT LIKE ?"}
        if logic not in operators:
            raise ValueError("Unknown logic operator %r" % logic)
        sql += " %s ESCAPE '%s'" % (operators[logic], LIKE_ESCAPE)
        parameters.append(json_element_pattern(p2))
    sql += " ORDER BY create_date"
    return _rows_to_list(cursor.execute(sql, tuple(parameters)).fetchall())


def thing_search(cursor, key):
    """
    根据标签搜索图片文件。
    Search image files by thing tag.

    :param cursor: cursor of database, sqlite3.Cursor
    :param key: thing tag, str
    :return: image file list, list
    """
    if is_empty_value(key):
        return []
    rows = cursor.execute(
        "SELECT image_file FROM Summary WHERE top5 LIKE ? ESCAPE '%s' "
        "ORDER BY create_date" % LIKE_ESCAPE,
        (json_element_pattern(key),)).fetchall()
    return _rows_to_list(rows)


def all_search(cursor, start_date, end_date, province, city, district, people, thing):
    """
    通过多个搜索条件搜索图片文件。
    Search image files by combining several conditions.

    原代码在此处引用了并不存在的thing列，只要填写标签就会抛出OperationalError。
    The original implementation referenced a ``thing`` column that does not
    exist, so entering a tag always raised an OperationalError.

    :param cursor: cursor of database, sqlite3.Cursor
    :param start_date: start date, str
    :param end_date: end date, str
    :param province: province name, str/None
    :param city: city name, str/None
    :param district: district name, str/None
    :param people: person name, str/None
    :param thing: thing tag, str/None
    :return: image file list, list
    """
    conditions = ["create_date >= DATE(?)", "create_date <= DATE(?)"]
    parameters = [start_date, end_date]
    for column, value in (("province", province), ("city", city),
                          ("district", district), ("person", people),
                          ("top5", thing)):
        if is_empty_value(value):
            continue
        clause, parameter = _match_clause(column, value)
        conditions.append(clause)
        parameters.append(parameter)
    sql = ("SELECT image_file FROM Summary WHERE %s ORDER BY create_date"
           % " AND ".join(conditions))
    return _rows_to_list(cursor.execute(sql, tuple(parameters)).fetchall())


def query_subclass(cursor, column, value):
    """
    查询某一子类下的所有图片。
    Query every image belonging to one subclass.

    :param cursor: cursor of database, sqlite3.Cursor
    :param column: group column (create_date/city/district/person/top5), str
    :param value: subclass value, str
    :return: image file list, list
    """
    clause, parameter = _match_clause(column, value)
    sql = ("SELECT image_file FROM Summary WHERE %s ORDER BY create_date" % clause)
    return _rows_to_list(cursor.execute(sql, (parameter,)).fetchall())


# 分类首页的分组查询。
# Grouping queries behind the index page of every category.
def _group_multi_valued(cursor, category):
    """
    对以JSON列表保存的类别（人物/标签）进行分组。
    Group a category whose values are stored as JSON lists (people/things).

    原代码从face_names.txt中读取人名，因此没有该文件时人物页面会直接崩溃，而且文本
    文件与数据库不同步时会取到空结果并抛出IndexError。这里直接从数据库中推导人名。
    The original code read the names from ``face_names.txt``, so the People page
    crashed outright when the file was missing, and raised an IndexError as soon
    as the text file and the database disagreed. The names are now derived from
    the database itself.

    :param cursor: cursor of database, sqlite3.Cursor
    :param category: category, Category
    :return: (column, value, cover image) tuples, list
    """
    column = category.group_column
    rows = cursor.execute(
        "SELECT %s, image_file FROM Summary WHERE %s IS NOT NULL "
        "ORDER BY create_date, image_file" % (column, column)).fetchall()
    covers = {}
    for raw_value, image_file in rows:
        try:
            values = json.loads(raw_value)
        except (TypeError, ValueError):
            logger.warning("Ignoring malformed %s value of %s", column, image_file)
            continue
        for value in values:
            covers.setdefault(value, image_file)
    return [(column, value, covers[value]) for value in sorted(covers)]


def _group_single_valued(cursor, category):
    """
    对以普通列保存的类别（日期/地点）进行分组，支持多级层次（城市->城区）。
    Group a category stored in plain columns (date/place), supporting a
    hierarchy such as city -> district.

    :param cursor: cursor of database, sqlite3.Cursor
    :param category: category, Category
    :return: (column, value, cover image) tuples, list
    """
    results = []

    def walk(level, filters):
        column = category.group_columns[level]
        conditions = ["%s IS NOT NULL" % column]
        conditions.extend("%s = ?" % name for name, _ in filters)
        # 使用MIN保证封面图片的选择是确定的：不带聚合函数时SQLite会返回任意一行。
        # MIN keeps the cover image deterministic; without an aggregate SQLite
        # is free to return an arbitrary row of the group.
        sql = ("SELECT %s, MIN(image_file) FROM Summary WHERE %s "
               "GROUP BY %s ORDER BY %s"
               % (column, " AND ".join(conditions), column, column))
        rows = cursor.execute(sql, tuple(value for _, value in filters)).fetchall()
        for value, image_file in rows:
            results.append((column, value, image_file))
            if level + 1 < len(category.group_columns):
                walk(level + 1, filters + [(column, value)])

    walk(0, [])
    return results


def group_images(cursor, category):
    """
    为分类首页查询每个子类及其封面图片。
    Query every subclass and its cover image for the index page of a category.

    :param cursor: cursor of database, sqlite3.Cursor
    :param category: category or category name, Category/str
    :return: (column, value, cover image) tuples, list
    """
    if not hasattr(category, "group_columns"):
        category = registry.get_category(category)
    if category.multi_valued:
        return _group_multi_valued(cursor, category)
    return _group_single_valued(cursor, category)


# 图片处理过程中使用的写入函数。
# Write operations used while processing images.
def get_all_images_in_table(cursor, table):
    """
    获取表中记录的所有图片文件。
    Get every image file recorded in a table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :return: image file list, list
    """
    check_table_name(table)
    rows = cursor.execute("SELECT image_file FROM %s" % table).fetchall()
    return _rows_to_list(rows)


def image_in_table(cursor, table, image_file):
    """
    检查图片文件是否已经记录在表中。
    Check whether an image file is already recorded in a table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :param image_file: image file, str
    :return: whether the image is in the table, bool
    """
    check_table_name(table)
    rows = cursor.execute(
        "SELECT 1 FROM %s WHERE image_file = ? LIMIT 1" % table,
        (image_file,)).fetchall()
    return len(rows) != 0


def mark_image_processed(cursor, table, image_file):
    """
    在子表中记录图片已被该类别处理过。
    Record in a sub table that an image has been processed by that category.

    子表只有image_file一列，原代码却向其中插入了整个字段字典，因此每一次导入都会以
    "table Date has no column named create_date"失败——这是导入功能完全不可用的根因。
    A sub table only has an ``image_file`` column, but the original code
    inserted the whole field dictionary into it, so every import failed with
    "table Date has no column named create_date". This was the reason importing
    never worked at all.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :param image_file: image file, str
    :return None:
    """
    check_table_name(table)
    cursor.execute("INSERT OR IGNORE INTO %s (image_file) VALUES (?)" % table,
                   (image_file,))


def insert_image(cursor, table, key_value_dict):
    """
    向表中插入一条新纪录。
    Insert a new record into a table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :param key_value_dict: column values, dict
    :return None:
    """
    check_table_name(table)
    keys = [check_column_name(key) for key in key_value_dict]
    values = tuple(key_value_dict[key] for key in keys)
    sql = ("INSERT INTO %s (%s) VALUES (%s)"
           % (table, ", ".join(keys), ", ".join(["?"] * len(keys))))
    cursor.execute(sql, values)


def update_image(cursor, table, image_file, key_value_dict):
    """
    更新表中image_file对应的记录。
    Update the record of an image file in a table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :param image_file: image file, str
    :param key_value_dict: column values, dict
    :return None:
    """
    check_table_name(table)
    if not key_value_dict:
        return
    keys = [check_column_name(key) for key in key_value_dict]
    values = [key_value_dict[key] for key in keys]
    sql = ("UPDATE %s SET %s WHERE image_file = ?"
           % (table, ", ".join("%s = ?" % key for key in keys)))
    cursor.execute(sql, tuple(values) + (image_file,))


def upsert_summary(cursor, image_file, key_value_dict, md5=None):
    """
    向表Summary中写入图片信息：已存在则更新，否则插入。
    Write image information into the Summary table, updating an existing record
    or inserting a new one.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :param key_value_dict: column values, dict
    :param md5: md5 of the image file, str/None
    :return None:
    """
    if image_in_table(cursor, SUMMARY_TABLE, image_file):
        update_image(cursor, SUMMARY_TABLE, image_file, key_value_dict)
        return
    record = dict(key_value_dict)
    record["image_file"] = image_file
    if md5 is not None:
        record["md5"] = md5
    insert_image(cursor, SUMMARY_TABLE, record)


def delete_image_from_table(cursor, table, image_file):
    """
    从表中删除图片文件对应的记录。
    Delete the record of an image file from a table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :param image_file: image file, str
    :return None:
    """
    check_table_name(table)
    cursor.execute("DELETE FROM %s WHERE image_file = ?" % table, (image_file,))


def delete_image_everywhere(cursor, image_file):
    """
    从所有表中删除图片文件对应的记录。
    Delete the records of an image file from every table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :return None:
    """
    delete_image_from_table(cursor, SUMMARY_TABLE, image_file)
    for category in registry.CATEGORIES:
        delete_image_from_table(cursor, category.name, image_file)


# 子类中单张图片的修改。
# Modifying a single image inside a subclass.
def _query_columns(cursor, image_file, columns):
    """
    查询表Summary中若干列的数值。
    Query several column values of an image in the Summary table.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :param columns: column names, iterable of str
    :return: column name to value mapping, dict/None
    """
    columns = [check_column_name(column) for column in columns]
    rows = cursor.execute(
        "SELECT %s FROM Summary WHERE image_file = ?" % ", ".join(columns),
        (image_file,)).fetchall()
    if not rows:
        return None
    return dict(zip(columns, rows[0]))


def _remove_json_index(raw_value, index):
    """
    从JSON列表中删除指定位置的元素。
    Remove the element at a given position from a JSON list.

    :param raw_value: json encoded list, str/None
    :param index: index of the element to remove, int
    :return: new json value (None when the list becomes empty) and the removed
        element, (str/None, object)
    """
    if raw_value is None:
        return None, None
    values = json.loads(raw_value)
    if index >= len(values):
        return raw_value, None
    removed = values.pop(index)
    if not values:
        return None, removed
    return json.dumps(values, ensure_ascii=False), removed


def remove_image_from_subclass(cursor, category_name, subclass, image_file):
    """
    将一张图片从某个子类中移除（例如模型把猫误判成了狗）。
    Remove one image from a subclass, for instance when the model mistook a cat
    for a dog.

    与之相关的所有JSON列（人脸框、特征、链接名）都会同步删除同一位置的元素。原代码在
    同步bbox和feature时错误地重复查询了链接列，导致这两列被链接名覆盖。
    Every related JSON column (bounding box, feature, link name) drops the
    element at the same position. The original code queried the link column
    again while syncing ``bbox`` and ``feature``, overwriting both with link
    names.

    :param cursor: cursor of database, sqlite3.Cursor
    :param category_name: category name, str
    :param subclass: subclass name, str
    :param image_file: image file, str
    :return: name of the image link that has to be deleted, str/None
    """
    category = registry.get_category(category_name)
    if not category.multi_valued:
        raise ValueError("Category %s does not support removing single images"
                         % category_name)
    columns = [category.group_column, category.link_column]
    columns.extend(category.synced_columns)
    values = _query_columns(cursor, image_file, columns)
    if values is None or values[category.group_column] is None:
        logger.warning("No %s record for %s", category_name, image_file)
        return None

    members = json.loads(values[category.group_column])
    if subclass not in members:
        logger.warning("%s does not belong to subclass %s", image_file, subclass)
        return None
    index = members.index(subclass)

    updates = {}
    deleted_link = None
    for column in columns:
        new_value, removed = _remove_json_index(values[column], index)
        updates[column] = new_value
        if column == category.link_column:
            deleted_link = removed
    update_image(cursor, SUMMARY_TABLE, image_file, updates)
    return deleted_link


def rename_subclass(cursor, category_name, column, old_name, new_name):
    """
    重命名一个子类。
    Rename a subclass.

    列名由调用方给出：一个类别可以有多级分组（地点分为城市和城区），只用类别的主分组列
    会把城区的重命名写到城市那一列上。
    The column is supplied by the caller because a category can group on
    several levels: a place is grouped by city and by district, and using only
    the primary group column would write the rename of a district into the city
    column.

    :param cursor: cursor of database, sqlite3.Cursor
    :param category_name: category name, str
    :param column: group column holding the subclass, str
    :param old_name: current name of the subclass, str
    :param new_name: new name of the subclass, str
    :return: number of modified images, int
    """
    category = registry.get_category(category_name)
    check_column_name(column)
    if column not in category.group_columns:
        raise ValueError("%r is not a group column of category %s"
                         % (column, category_name))
    if not category.multi_valued:
        cursor.execute("UPDATE Summary SET %s = ? WHERE %s = ?" % (column, column),
                       (new_name, old_name))
        return cursor.rowcount

    image_files = query_subclass(cursor, column, old_name)
    for image_file in image_files:
        values = _query_columns(cursor, image_file, [column])
        if values is None or values[column] is None:
            continue
        members = json.loads(values[column])
        members = [new_name if member == old_name else member for member in members]
        update_image(cursor, SUMMARY_TABLE, image_file,
                     {column: json.dumps(members, ensure_ascii=False)})
    return len(image_files)


def query_image_links(cursor, image_file):
    """
    查询一张图片在输出目录中建立的所有链接的相对路径。
    Query the relative paths of every link an image has in the output directory.

    链接的结构由类别注册表描述，因此新增类别后本函数无需修改。
    The structure of the links is described by the category registry, so this
    function does not have to change when a category is added.

    :param cursor: cursor of database, sqlite3.Cursor
    :param image_file: image file, str
    :return: relative link paths, list
    """
    links = registry.all_links()
    columns = []
    for link in links:
        columns.extend(link.path_columns)
        columns.append(link.link_column)
    # 去重同时保持顺序。
    # Deduplicate while keeping the order.
    columns = list(dict.fromkeys(columns))
    values = _query_columns(cursor, image_file, columns)
    if values is None:
        return []

    image_links = []
    for link in links:
        link_value = values.get(link.link_column)
        if link_value is None:
            continue
        if link.multi_valued:
            image_links.extend(_multi_valued_links(link, values))
            continue
        parts = [values.get(column) for column in link.path_columns]
        parts = [part for part in parts if part is not None]
        image_links.append(os.path.join(link.root, *(parts + [link_value])))
    return image_links


def _multi_valued_links(link, values):
    """
    展开以JSON列表保存的链接（人物/标签）。
    Expand the links of a category whose values are stored as JSON lists.

    :param link: link specification, LinkSpec
    :param values: column values of the image, dict
    :return: relative link paths, list
    """
    directory_column = link.path_columns[-1]
    raw_directories = values.get(directory_column)
    raw_names = values.get(link.link_column)
    if raw_directories is None or raw_names is None:
        return []
    try:
        directories = json.loads(raw_directories)
        names = json.loads(raw_names)
    except (TypeError, ValueError):
        logger.warning("Ignoring malformed link record of %s", link.root)
        return []
    image_links = []
    for directory, name in zip(directories, names):
        # 建立链接失败时对应的名称为null，此时没有需要删除的文件。
        # A null name means creating that link failed, so there is no file.
        if name is None:
            continue
        image_links.append(os.path.join(link.root, directory, name))
    return image_links
