#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
界面使用的数据库会话。
The database session used by the GUI.

原代码在模块顶层执行sqlite3.connect()，因此只要导入主模块就会在当前目录下创建
record/info.db，导入顺序也决定了数据库是否可用，而且连接永远无法被替换（测试无从下手）。
这里把连接收敛到一个显式的会话对象中，由应用入口打开、由主窗口关闭。
The original code called ``sqlite3.connect()`` at module level, so merely
importing the main module created ``record/info.db`` in the current directory,
the import order decided whether the database worked at all and the connection
could never be replaced, which made the UI untestable. The connection now lives
in an explicit session object opened by the entry point and closed by the main
window.
"""

import logging

from core import db

logger = logging.getLogger(__name__)


class Session(object):
    """
    界面共享的只读数据库会话。
    The read mostly database session shared by the GUI.
    """

    def __init__(self):
        self._conn = None

    def open(self, database=None):
        """
        打开数据库连接。
        Open the database connection.

        :param database: database file, str/None
        :return None:
        """
        if self._conn is not None:
            self.close()
        self._conn = db.connect(database)
        logger.debug("Database session opened.")

    def close(self):
        """
        关闭数据库连接。
        Close the database connection.

        :return None:
        """
        if self._conn is None:
            return
        self._conn.close()
        self._conn = None
        logger.debug("Database session closed.")

    @property
    def is_open(self):
        """
        判断会话是否已经打开。
        Tell whether the session is open.

        :return: whether the session is open, bool
        """
        return self._conn is not None

    @property
    def cursor(self):
        """
        获取数据库游标。
        Get a database cursor.

        :return: cursor, sqlite3.Cursor
        :raises RuntimeError: when the session has not been opened
        """
        if self._conn is None:
            raise RuntimeError("The database session has not been opened.")
        return self._conn.cursor()

    def commit(self):
        """
        提交当前事务。
        Commit the current transaction.

        :return None:
        """
        if self._conn is not None:
            self._conn.commit()

    def refresh(self):
        """
        结束当前的读事务，以便看到其他连接提交的数据。
        End the current read transaction so that data committed by another
        connection becomes visible.

        导入线程使用自己的连接写入数据，界面若一直停留在同一个读事务中就看不到新照片，
        原来只能重启应用才能刷新。
        The import worker writes through its own connection, and the GUI could
        not see the new photos while it stayed inside the same read
        transaction. Restarting the application used to be the only way to
        refresh it.

        :return None:
        """
        if self._conn is not None:
            self._conn.rollback()


# 界面共享的会话实例。
# The session instance shared by the GUI.
SESSION = Session()
