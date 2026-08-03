#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Wed Jun 26 17:18:51 2019
@author: wangxin

标签名称的持久化。
Persisting the names of the thing tags.

原模块中的两个函数只有文档字符串而没有函数体，因此load_thing_names()返回None、
save_thing_names(names)因为签名不接受参数而抛出TypeError——只要重命名一个标签
子类，界面就会崩溃。这里给出与人脸名称一致的实现。
Both functions of the original module consisted of a docstring and nothing
else, so ``load_thing_names()`` returned None and ``save_thing_names(names)``
raised a TypeError because the signature took no argument. Renaming a thing
subclass therefore always crashed the UI. They are implemented here the same
way the face names are.
"""

from core import config

from .common_utils import load_lines, save_lines


def load_thing_names(txt_file=None):
    """
    从文本文件中加载标签名称。
    Load the thing tag names from a text file.

    :param txt_file: txt file, str/None
    :return: thing names, list
    """
    if txt_file is None:
        txt_file = config.THING_NAME_FILE
    return load_lines(txt_file)


def save_thing_names(thing_names, txt_file=None):
    """
    将标签名称保存至文本文件中。
    Save the thing tag names into a text file.

    :param thing_names: thing names, list
    :param txt_file: txt file, str/None
    :return None:
    """
    if txt_file is None:
        txt_file = config.THING_NAME_FILE
    save_lines(txt_file, thing_names)
