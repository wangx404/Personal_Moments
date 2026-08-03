#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
图形界面的入口。
Entry point of the graphical interface.
"""

import logging
import sys

from PyQt5.QtWidgets import QApplication

from core import config
from core.logging_config import setup_logging

from .main_window import MainWindow
from .session import SESSION

logger = logging.getLogger(__name__)


def main(argv=None):
    """
    启动应用。
    Start the application.

    :param argv: command line arguments, list/None
    :return: process exit code, int
    """
    setup_logging()
    config.ensure_directories()

    application = QApplication(argv if argv is not None else sys.argv)
    # 数据库连接在这里打开，而不是在导入模块时创建：原代码在模块顶层调用
    # sqlite3.connect()，仅仅导入主模块就会在当前目录下建立数据库文件。
    # The database connection is opened here instead of at import time. The
    # original code called sqlite3.connect() at module level, so merely
    # importing the main module created a database file in the current
    # directory.
    SESSION.open()
    try:
        window = MainWindow()
        window.show()
        return application.exec_()
    finally:
        SESSION.close()
