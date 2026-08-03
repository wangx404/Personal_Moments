#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
EXIF信息的读取。
Reading EXIF information.

拍摄时间和GPS坐标并不保存在EXIF的主IFD中，而是分别位于Exif子IFD和GPS子IFD里。
原代码使用Pillow的私有方法``_getexif()``隐式地合并了它们，该方法从未被正式支持；
本模块使用公开的``getexif()``并显式读取子IFD。
The capture time and the GPS coordinates do not live in the main EXIF IFD but
in the Exif and GPS sub IFDs. The original code relied on Pillow's private
``_getexif()`` helper to merge them implicitly, which was never a supported
API. This module uses the public ``getexif()`` and reads the sub IFDs
explicitly.
"""

import logging

from PIL import Image

logger = logging.getLogger(__name__)

# 子IFD的指针标签。
# Pointer tags of the sub IFDs.
EXIF_IFD_POINTER = 0x8769
GPS_IFD_POINTER = 0x8825


def _get_sub_ifd(exif, pointer):
    """
    读取EXIF中的子IFD。
    Read a sub IFD of an EXIF block.

    :param exif: exif block, PIL.Image.Exif
    :param pointer: sub ifd pointer tag, int
    :return: sub ifd tags, dict
    """
    try:
        return dict(exif.get_ifd(pointer))
    except Exception:
        logger.debug("Cannot read EXIF sub IFD 0x%04x", pointer)
        return {}


def read_exif(image_file):
    """
    读取图片的EXIF信息，主IFD与Exif子IFD会被合并。
    Read the EXIF of an image, merging the main IFD with the Exif sub IFD.

    :param image_file: image file path, str
    :return: exif tags, dict
    """
    try:
        with Image.open(image_file) as image:
            exif = image.getexif()
            if not exif:
                return {}
            tags = dict(exif)
            tags.update(_get_sub_ifd(exif, EXIF_IFD_POINTER))
            return tags
    except Exception:
        logger.debug("Cannot read EXIF of %s", image_file)
        return {}


def read_gps_ifd(image_file):
    """
    读取图片EXIF中的GPS子IFD。
    Read the GPS sub IFD from the EXIF of an image.

    :param image_file: image file path, str
    :return: gps tags, dict
    """
    try:
        with Image.open(image_file) as image:
            exif = image.getexif()
            if not exif:
                return {}
            return _get_sub_ifd(exif, GPS_IFD_POINTER)
    except Exception:
        logger.debug("Cannot read GPS information of %s", image_file)
        return {}
