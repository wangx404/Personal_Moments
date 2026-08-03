#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
日志配置。
Logging configuration.

原代码在后端模块中直接使用print输出处理进度和错误，调用方既无法关闭这些输出，也无法
区分正常进度和错误。改用logging之后，命令行和界面可以各自决定输出的详细程度。
The original code printed progress and errors directly from the backend
modules, so callers could neither silence them nor tell progress apart from
errors. With ``logging`` the command line and the GUI can each choose how
verbose they want to be.
"""

import logging

DEFAULT_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(verbose=False):
    """
    配置根日志记录器。
    Configure the root logger.

    :param verbose: whether to emit debug messages, bool
    :return None:
    """
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format=DEFAULT_FORMAT)
