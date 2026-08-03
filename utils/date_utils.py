#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Fri Mar 29 14:21:00 2019
@author: wangxin

从图片中提取拍摄日期，并计算日期所在的周。
Extracting the creation date of an image and computing the week it belongs to.
"""

import datetime
import logging
import os
import time

from .common_utils import has_exif
from .exif_utils import read_exif

logger = logging.getLogger(__name__)

# EXIF中"拍摄时间"的标签编号。
# EXIF tag number of "DateTimeOriginal".
EXIF_DATE_TIME_ORIGINAL = 36867
# EXIF中"数字化时间"的标签编号，作为拍摄时间缺失时的备选。
# EXIF tag number of "DateTimeDigitized", used when the original is missing.
EXIF_DATE_TIME_DIGITIZED = 36868
# 主IFD中的"文件修改时间"，作为最后的备选。
# The file change time of the main IFD, used as a last resort.
EXIF_DATE_TIME = 306
EXIF_DATE_TAGS = (EXIF_DATE_TIME_ORIGINAL, EXIF_DATE_TIME_DIGITIZED, EXIF_DATE_TIME)

DATE_FORMAT = "%Y-%m-%d"
WEEK_SEPARATOR = "to"


def _get_time_stamp_by_exif(image_file):
    """
    通过文件的exif信息获取文件的创建日期。
    Get the creation date of an image from its EXIF.

    EXIF中的时间戳格式为"YYYY:MM:DD HH:mm:SS"。
    An EXIF time stamp has the format "YYYY:MM:DD HH:mm:SS".

    :param image_file: image file path, str
    :return: date string in format of "YYYY-MM-DD", str/None
    """
    tags = read_exif(image_file)
    for tag in EXIF_DATE_TAGS:
        time_str = tags.get(tag)
        if not isinstance(time_str, str):
            continue
        date_str = time_str.split(" ")[0].replace(":", "-")
        try:
            datetime.datetime.strptime(date_str, DATE_FORMAT)
        except ValueError:
            logger.debug("Malformed EXIF time stamp %r in %s", time_str, image_file)
            continue
        return date_str
    return None


def _get_time_stamp_by_file(image_file):
    """
    通过文件的属性信息获取文件的创建日期。
    Get the creation date of an image from its file attributes.

    :param image_file: image file path, str
    :return: date string in format of "YYYY-MM-DD", str
    """
    stamp = min(os.path.getctime(image_file), os.path.getmtime(image_file))
    return time.strftime(DATE_FORMAT, time.localtime(stamp))


def get_time_stamp(image_file):
    """
    获取输入图像文件的创建日期。
    Get the creation date of an image file.

    对于包含exif信息的图像，优先通过exif查询，否则回退到文件属性。
    The EXIF is preferred when the format can carry it, otherwise the file
    attributes are used.

    :param image_file: image file path, str
    :return: date string in format of "YYYY-MM-DD", str
    """
    if has_exif(image_file):
        date_str = _get_time_stamp_by_exif(image_file)
        if date_str is not None:
            return date_str
    return _get_time_stamp_by_file(image_file)


def date2week_date(date):
    """
    将输入的date转化为date所在week的date字符串。
    Transform a date string into the week it belongs to.

    例如2010-01-01属于2009年第53周的第5天，本周的起止日期为2009-12-28和2010-01-03，
    因此输入"2010-01-01"时输出"2009-12-28to2010-01-03"。
    For example 2010-01-01 is the 5th day of the 53rd week of 2009, that week
    runs from 2009-12-28 to 2010-01-03, so the input "2010-01-01" produces
    "2009-12-28to2010-01-03".

    :param date: date string in format of "YYYY-MM-DD", str
    :return: "<start date>to<end date>" of that week, str
    """
    parsed = datetime.datetime.strptime(date, DATE_FORMAT).date()
    day_index = parsed.isoweekday()
    start_date = parsed - datetime.timedelta(days=day_index - 1)
    end_date = parsed + datetime.timedelta(days=7 - day_index)
    return start_date.isoformat() + WEEK_SEPARATOR + end_date.isoformat()
