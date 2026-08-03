#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库连接与表结构管理。
Database connection and schema management.

表结构完全由类别注册表推导得出，因此向注册表中增加一个类别就会自动增加对应的表和列，
已有的数据库也会通过ALTER TABLE自动升级。
The schema is derived entirely from the category registry, so adding a
category to the registry automatically adds the corresponding table and
columns; existing databases are upgraded in place with ALTER TABLE.
"""

import logging
import sqlite3
from contextlib import contextmanager

from . import categories as registry
from . import config
from .categories import BASE_SUMMARY_COLUMNS, SUMMARY_TABLE, summary_columns

logger = logging.getLogger(__name__)

# 为常用的查询列建立索引，避免在大数据库上全表扫描。
# Index the columns used by the browsing pages to avoid full table scans.
_INDEXED_COLUMNS = ("create_date", "province", "city", "district")


def check_table_name(table):
    """
    校验表名。表名会被拼接进SQL语句，因此必须来自白名单。
    Validate a table name. Table names are interpolated into SQL statements and
    therefore have to come from a white list.

    :param table: table name, str
    :return table: the validated table name, str
    :raises ValueError: when the table name is unknown
    """
    known = registry.table_names()
    if table not in known:
        raise ValueError("Unknown table %r, expected one of %s"
                         % (table, sorted(known)))
    return table


def check_column_name(column):
    """
    校验列名。列名同样会被拼接进SQL语句。
    Validate a column name, which is also interpolated into SQL statements.

    :param column: column name, str
    :return column: the validated column name, str
    :raises ValueError: when the column is not part of the Summary table
    """
    known = set(item.name for item in summary_columns())
    if column not in known:
        raise ValueError("Unknown column %r, expected one of %s"
                         % (column, sorted(known)))
    return column


def _summary_creation_sql():
    """
    生成表Summary的建表语句。
    Build the CREATE TABLE statement of the Summary table.

    :return: sql statement, str
    """
    definitions = ", ".join("%s %s" % (column.name, column.sql_type)
                            for column in summary_columns())
    return "CREATE TABLE IF NOT EXISTS %s (%s)" % (SUMMARY_TABLE, definitions)


def _subtable_creation_sql(table):
    """
    生成子表的建表语句。子表只用于记录"该图片已被此类别处理过"。
    Build the CREATE TABLE statement of a sub table. A sub table only records
    that an image has already been processed by that category.

    :param table: table name, str
    :return: sql statement, str
    """
    return ("CREATE TABLE IF NOT EXISTS %s (image_file nvarchar PRIMARY KEY)"
            % check_table_name(table))


def _existing_columns(cursor, table):
    """
    查询表中已经存在的列。
    Query the columns a table currently has.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :return: existing column names, set
    """
    rows = cursor.execute("PRAGMA table_info(%s)" % check_table_name(table)).fetchall()
    return set(row[1] for row in rows)


def ensure_schema(conn):
    """
    创建缺失的表和列。该函数可以重复调用，用于新建数据库和升级旧数据库。
    Create missing tables and columns. The function is idempotent and is used
    both to create a new database and to upgrade an older one.

    :param conn: database connection, sqlite3.Connection
    :return None:
    """
    cursor = conn.cursor()
    cursor.execute(_summary_creation_sql())
    for category in registry.CATEGORIES:
        cursor.execute(_subtable_creation_sql(category.name))

    # 旧版本的数据库可能缺少新类别的列，此处补齐。
    # Databases written by an older version may lack the columns of a newly
    # registered category, so add them here.
    existing = _existing_columns(cursor, SUMMARY_TABLE)
    for column in summary_columns():
        if column.name in existing:
            continue
        # 主键只能在建表时声明，补列时退化为普通列。
        # A primary key can only be declared at creation time; when adding a
        # column later it degrades to an ordinary one.
        sql_type = column.sql_type.replace("PRIMARY KEY", "").strip()
        logger.info("Adding column %s to table %s", column.name, SUMMARY_TABLE)
        cursor.execute("ALTER TABLE %s ADD COLUMN %s %s"
                       % (SUMMARY_TABLE, column.name, sql_type))

    for column in _INDEXED_COLUMNS:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_summary_%s ON %s (%s)"
                       % (column, SUMMARY_TABLE, column))
    conn.commit()


def connect(database=None):
    """
    连接数据库并确保表结构是最新的。
    Connect to the database and make sure the schema is up to date.

    :param database: database file, str/Path/None (default: config.DATABASE_FILE)
    :return conn: database connection, sqlite3.Connection
    """
    if database is None:
        database = config.DATABASE_FILE
        config.ensure_directories()
    conn = sqlite3.connect(str(database))
    ensure_schema(conn)
    return conn


@contextmanager
def connection(database=None):
    """
    数据库连接的上下文管理器：正常退出时提交，异常时回滚，最后总是关闭连接。
    Context manager for a database connection: commit on success, roll back on
    error and always close the connection.

    原代码在处理线程中直接调用conn.close()，一旦中途抛出异常连接就会泄漏，
    而CheckThread更是完全没有提交事务，导致删除操作被静默丢弃。
    The original code called ``conn.close()`` at the end of a worker, leaking
    the connection whenever an exception was raised in between, and the
    integrity check never committed at all so its deletions were silently lost.

    :param database: database file, str/Path/None
    :return: database connection, sqlite3.Connection
    """
    conn = connect(database)
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def table_exists(cursor, table):
    """
    检查表是否存在。
    Check whether a table exists.

    :param cursor: cursor of database, sqlite3.Cursor
    :param table: table name, str
    :return: whether the table exists, bool
    """
    check_table_name(table)
    rows = cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchall()
    return len(rows) != 0


def base_column_names():
    """
    获取与类别无关的列名。
    Get the names of the columns that do not belong to a category.

    :return: column names, tuple
    """
    return tuple(column.name for column in BASE_SUMMARY_COLUMNS)
