#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
类别注册表。
Category registry.

一个"类别"就是一种整理照片的方式（日期/地点/人物/标签）。原先增加一个新的类别需要
修改数据库模式、四五个查询函数、两个字典和若干界面类；现在只需要在本文件中增加一个
Category声明，模式、查询、链接管理和界面页面都会自动适配。
A "category" is one way of sorting photos (date/place/people/thing). Adding a
new one used to require editing the database schema, half a dozen query
functions, two dispatch dictionaries and several UI classes. Now a single
``Category`` declaration in this file is enough: schema, queries, link
bookkeeping and UI pages are all derived from it.
"""

from collections import OrderedDict


class Column(object):
    """
    表格中的一列。
    A single column of a table.
    """

    __slots__ = ("name", "sql_type")

    def __init__(self, name, sql_type):
        """
        :param name: column name, str
        :param sql_type: sqlite column type, str
        """
        self.name = name
        self.sql_type = sql_type

    def __repr__(self):
        return "Column(%r, %r)" % (self.name, self.sql_type)


class LinkSpec(object):
    """
    描述某一类别在输出目录中建立的图片链接。
    Describes the image links a category creates in the output directory.

    链接的完整路径为 OUTPUT_DIR/root/<path_columns的值.../<link_column的值>。
    The full path of a link is
    ``OUTPUT_DIR/root/<values of path_columns>.../<value of link_column>``.
    """

    __slots__ = ("root", "path_columns", "link_column", "multi_valued")

    def __init__(self, root, path_columns, link_column, multi_valued=False):
        """
        :param root: top level directory under the output directory, str
        :param path_columns: Summary columns forming the sub directories, tuple
        :param link_column: Summary column holding the link file name, str
        :param multi_valued: whether the columns hold JSON lists, bool
        """
        self.root = root
        self.path_columns = tuple(path_columns)
        self.link_column = link_column
        self.multi_valued = multi_valued


class Category(object):
    """
    一种照片整理方式的完整描述。
    The complete description of one way of sorting photos.
    """

    def __init__(self, name, group_columns, summary_columns, links,
                 multi_valued=False, synced_columns=(), renamable=False,
                 deletable=False, implemented=True):
        """
        :param name: table name and UI label (e.g. "People"), str
        :param group_columns: Summary columns used to build the index page, tuple
        :param summary_columns: extra columns this category adds to Summary, tuple
        :param links: image links this category creates, tuple of LinkSpec
        :param multi_valued: whether group columns hold JSON lists, bool
        :param synced_columns: JSON list columns that stay index-aligned with
            the group column and therefore have to be updated together, tuple
        :param renamable: whether a subclass can be renamed from the UI, bool
        :param deletable: whether an image can be removed from a subclass, bool
        :param implemented: whether the sorting pipeline exists, bool
        """
        self.name = name
        self.group_columns = tuple(group_columns)
        self.summary_columns = tuple(summary_columns)
        self.links = tuple(links)
        self.multi_valued = multi_valued
        self.synced_columns = tuple(synced_columns)
        self.renamable = renamable
        self.deletable = deletable
        self.implemented = implemented

    @property
    def group_column(self):
        """
        主分组列，用于重命名和删除操作。
        The primary group column, used by rename and delete operations.

        :return: column name, str
        """
        return self.group_columns[0]

    @property
    def link_column(self):
        """
        主链接列，与主分组列一一对应。
        The primary link column, index-aligned with the primary group column.

        :return: column name, str/None
        """
        for link in self.links:
            if self.group_column in link.path_columns:
                return link.link_column
        return self.links[0].link_column if self.links else None

    def __repr__(self):
        return "Category(%r)" % self.name


DATE = Category(
    name="Date",
    group_columns=("create_date",),
    summary_columns=(
        Column("create_date", "date"),
        Column("image_name_date", "nvarchar"),
        Column("create_week", "char(22)"),
        Column("image_name_week", "nvarchar"),
    ),
    links=(
        LinkSpec("Date", ("create_date",), "image_name_date"),
        LinkSpec("Week", ("create_week",), "image_name_week"),
    ),
)

PLACE = Category(
    name="Place",
    group_columns=("city", "district"),
    summary_columns=(
        Column("gps_latitude_d", "char(1)"),
        Column("gps_latitude", "decimal(3,6)"),
        Column("gps_longitude_d", "char(1)"),
        Column("gps_longitude", "decimal(3,6)"),
        Column("nation", "nvarchar"),
        Column("province", "nvarchar"),
        Column("city", "nvarchar"),
        Column("district", "nvarchar"),
        Column("street", "nvarchar"),
        Column("street_number", "nvarchar"),
        Column("image_name_address", "nvarchar"),
    ),
    links=(
        LinkSpec("Place", ("province", "city", "district"), "image_name_address"),
    ),
)

PEOPLE = Category(
    name="People",
    group_columns=("person",),
    summary_columns=(
        Column("bbox", "text"),
        Column("feature", "text"),
        Column("person", "text"),
        Column("image_name_person", "text"),
    ),
    links=(
        LinkSpec("People", ("person",), "image_name_person", multi_valued=True),
    ),
    multi_valued=True,
    synced_columns=("bbox", "feature"),
    renamable=True,
    deletable=True,
)

THING = Category(
    name="Thing",
    group_columns=("top5",),
    summary_columns=(
        Column("top5", "text"),
        Column("image_name_thing", "text"),
    ),
    links=(
        LinkSpec("Thing", ("top5",), "image_name_thing", multi_valued=True),
    ),
    multi_valued=True,
    renamable=True,
    deletable=True,
    implemented=False,
)

# 注册表本身。增加新类别时，在此处追加即可。
# The registry itself. Append here to add a new category.
CATEGORIES = (DATE, PLACE, PEOPLE, THING)

SUMMARY_TABLE = "Summary"

# 表Summary中与任何类别无关的列。
# Columns of the Summary table that do not belong to any category.
BASE_SUMMARY_COLUMNS = (
    Column("image_file", "nvarchar PRIMARY KEY"),
    Column("md5", "char(32)"),
)

# 本模块中的查询函数都在调用时读取CATEGORIES，而不是把结果固化成模块常量：注册表是
# 唯一的事实来源，任何一处把它快照下来都会让新增的类别在那里失效。
# The lookup functions below read CATEGORIES when they are called instead of
# freezing their result into module constants. The registry is the single
# source of truth, and any place that snapshots it silently stops seeing newly
# added categories.


def categories_by_name():
    """
    获取名称到类别的映射。
    Get the mapping from a name to its category.

    :return: name to category mapping, OrderedDict
    """
    return OrderedDict((category.name, category) for category in CATEGORIES)


def table_names():
    """
    获取所有表格的名称，用于表名校验。
    Get the names of every table, used to validate table names.

    :return: table names, frozenset
    """
    return frozenset([SUMMARY_TABLE] + [category.name for category in CATEGORIES])


def get_category(name):
    """
    根据名称获取类别。
    Look up a category by name.

    :param name: category name, str
    :return: category, Category
    :raises KeyError: when the name is unknown
    """
    known = categories_by_name()
    try:
        return known[name]
    except KeyError:
        raise KeyError("Unknown category %r, expected one of %s"
                       % (name, sorted(known)))


def summary_columns():
    """
    获取表Summary的所有列。
    Get every column of the Summary table.

    :return: columns, list of Column
    """
    columns = list(BASE_SUMMARY_COLUMNS)
    for category in CATEGORIES:
        columns.extend(category.summary_columns)
    return columns


def category_of_column(column_name):
    """
    查找某一列所属的类别。
    Find the category a Summary column belongs to.

    :param column_name: column name, str
    :return: owning category, Category/None
    """
    for category in CATEGORIES:
        for column in category.summary_columns:
            if column.name == column_name:
                return category
    return None


def column_is_multi_valued(column_name):
    """
    判断某一列是否存储JSON列表（人名/标签），此类列需要使用LIKE进行匹配。
    Tell whether a column stores a JSON list (person names/tags). Such columns
    have to be matched with LIKE instead of equality.

    :param column_name: column name, str
    :return: whether the column stores a JSON list, bool
    """
    category = category_of_column(column_name)
    if category is None:
        return False
    return category.multi_valued and column_name in category.group_columns


def all_links():
    """
    获取所有类别建立的链接描述。
    Get the link descriptions of every category.

    :return: link specifications, list of LinkSpec
    """
    links = []
    for category in CATEGORIES:
        links.extend(category.links)
    return links
