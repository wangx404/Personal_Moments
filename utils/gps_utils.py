#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Tue May 14 15:06:46 2019
@author: wangxin

从图片中提取GPS坐标，并通过腾讯位置服务把坐标转换为地址。
Extracting GPS coordinates from images and turning them into addresses with
the Tencent location service.
"""

import hashlib
import logging

import requests

from core import config

from .common_utils import api_key_is_valid, has_exif, load_api_key
from .exif_utils import read_gps_ifd

logger = logging.getLogger(__name__)

# GPS子IFD中的标签编号。
# Tag numbers inside the GPS sub IFD.
GPS_LATITUDE_REF = 1
GPS_LATITUDE = 2
GPS_LONGITUDE_REF = 3
GPS_LONGITUDE = 4
GPS_ALTITUDE = 6

GEOCODER_SERVER = "https://apis.map.qq.com"
GEOCODER_PATH = "/ws/geocoder/v1"

# 密钥自检的返回码。
# Return codes of the API key self test.
TEST_SUCCESS = 0
TEST_INVOKE_ERROR = 1
TEST_NO_KEY_FILE = -1
TEST_BAD_KEY_FORMAT = -2


def _to_float(value):
    """
    将EXIF中的有理数转化为浮点数。
    Convert an EXIF rational into a float.

    Pillow 6以前用(分子, 分母)元组表示有理数，之后改用IFDRational对象。原代码只处理
    元组形式，因此在新版Pillow上解析坐标时会抛出TypeError。
    Before Pillow 6 a rational was a ``(numerator, denominator)`` tuple; newer
    versions return an ``IFDRational``. The original code only handled the
    tuple form and raised a TypeError with any recent Pillow.

    :param value: exif rational, tuple/IFDRational/float/int
    :return: value as a float, float
    """
    if isinstance(value, (tuple, list)):
        numerator, denominator = value[0], value[1]
        if not denominator:
            return 0.0
        return float(numerator) / float(denominator)
    return float(value)


def _calculate_degree(degree_list):
    """
    输入度分秒序列，解析得到GPS纬度/经度数值。
    Turn a degree/minute/second sequence into a decimal GPS coordinate.

    :param degree_list: GPS latitude/longitude as degree, minute, second
    :return: decimal degree, float
    """
    degree, minute, second = (_to_float(value) for value in degree_list[:3])
    return degree + minute / 60.0 + second / 3600.0


def _apply_reference(degree, reference):
    """
    根据南纬/西经标记确定坐标的符号。
    Apply the south/west marker to the sign of a coordinate.

    原代码忽略了这个标记，因此南半球和西半球的照片会被定位到完全错误的地方。
    The original code ignored the marker, so photos taken in the southern or
    western hemisphere were located on the wrong side of the planet.

    :param degree: decimal degree, float
    :param reference: hemisphere marker ("N"/"S"/"E"/"W"), str
    :return: signed decimal degree, float
    """
    if isinstance(reference, bytes):
        reference = reference.decode("ascii", "ignore")
    if isinstance(reference, str) and reference.strip().upper() in ("S", "W"):
        return -degree
    return degree


def _transform_gps_format(gps_info):
    """
    将GPS信息从原始格式转化为标准格式。
    Transform GPS info from its raw format into a standard one.

    :param gps_info: origin GPS information, dict
    :return: transformed GPS information, dict/None
    """
    for tag in (GPS_LATITUDE_REF, GPS_LATITUDE, GPS_LONGITUDE_REF, GPS_LONGITUDE):
        if tag not in gps_info:
            logger.debug("No latitude/longitude information in GPS block.")
            return None

    try:
        latitude = _calculate_degree(gps_info[GPS_LATITUDE])
        longitude = _calculate_degree(gps_info[GPS_LONGITUDE])
    except (TypeError, ValueError, IndexError):
        logger.debug("Malformed latitude/longitude information in GPS block.")
        return None

    new_gps_info = dict()
    new_gps_info["GPSLatitudeRef"] = gps_info[GPS_LATITUDE_REF]
    new_gps_info["GPSLatitude"] = _apply_reference(latitude, gps_info[GPS_LATITUDE_REF])
    new_gps_info["GPSLongitudeRef"] = gps_info[GPS_LONGITUDE_REF]
    new_gps_info["GPSLongitude"] = _apply_reference(longitude, gps_info[GPS_LONGITUDE_REF])
    try:
        new_gps_info["GPSAltitude"] = _to_float(gps_info[GPS_ALTITUDE])
    except (KeyError, TypeError, ValueError, IndexError):
        new_gps_info["GPSAltitude"] = None
    return new_gps_info


def get_gps_info(image_file):
    """
    如果图片的EXIF信息中存在GPS信息，将其提取返回。
    Get the GPS information of an image when its EXIF contains any.

    :param image_file: image file path, str
    :return: gps information, dict/None
    """
    if not has_exif(image_file):
        logger.debug("%s cannot carry EXIF information.", image_file)
        return None
    gps_info = read_gps_ifd(image_file)
    if not gps_info:
        logger.debug("%s does not have GPS information in EXIF.", image_file)
        return None
    return _transform_gps_format(gps_info)


def _calculate_sig(path, param, secret_key):
    """
    计算api调用签名。
    Calculate the API invocation signature.

    :param path: invoke path, str
    :param param: invoke parameters, str
    :param secret_key: invoke secret key, str
    :return: signature, str
    """
    return hashlib.md5((path + "?" + param + secret_key).encode("utf-8")).hexdigest()


def transform_address_format(address):
    """
    将中国以外的坐标转化为通用的标准格式。
    Transform an address outside of China into the standard format.

    :param address: address outside of China, dict
    :return: address in standard format, dict
    """
    new_address = dict()
    new_address["nation"] = "海外"
    new_address["province"] = address.get("nation") or "Unknown"
    new_address["city"] = address.get("ad_level_1") or "Unknown"
    new_address["district"] = address.get("ad_level_2") or "Unknown"
    new_address["street"] = None
    new_address["street_number"] = None
    return new_address


def _normalize_address(address):
    """
    补齐地址中缺失的字段，保证下游代码可以直接取值。
    Fill in the missing fields of an address so downstream code can read them
    unconditionally.

    原代码直接用address["province"]等取值，任何一个字段缺失都会让整个处理线程崩溃。
    The original code indexed ``address["province"]`` directly, so a single
    missing field brought the whole worker down.

    :param address: address information, dict
    :return: address with every expected field, dict
    """
    fields = ("nation", "province", "city", "district", "street", "street_number")
    return dict((field, address.get(field) or None) for field in fields)


def get_address_from_gps(gps_info, api_key, secret_key, timeout=None):
    """
    将GPS信息转化为地址信息。
    Turn GPS information into address information with the Tencent API.

    :param gps_info: GPS information, dict
    :param api_key: API invoke key, str
    :param secret_key: API secret key used for the signature, str
    :param timeout: network timeout in seconds, float/None
    :return: address information, dict/None
    """
    if timeout is None:
        timeout = config.GEOCODER_TIMEOUT
    latitude = "%.6f" % gps_info["GPSLatitude"]
    longitude = "%.6f" % gps_info["GPSLongitude"]
    invoke_param = "key=%s&location=%s,%s" % (api_key, latitude, longitude)
    invoke_sig = _calculate_sig(GEOCODER_PATH, invoke_param, secret_key)
    url = "%s%s?%s&sig=%s" % (GEOCODER_SERVER, GEOCODER_PATH, invoke_param, invoke_sig)

    try:
        # 原代码没有设置超时，一旦网络不通处理线程会被无限期挂起。
        # The original request had no timeout, so a stalled network hung the
        # worker forever.
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except Exception as error:
        logger.warning("Error happened when querying address: %s", error)
        return None

    if payload.get("status") != 0:
        logger.warning("Address query rejected: %s", payload.get("message"))
        return None
    address = payload.get("result", {}).get("address_component")
    if not address:
        logger.warning("Address query returned no address component.")
        return None

    nation = address.get("nation")
    if not nation:
        return None
    if nation != "中国":
        address = transform_address_format(address)
    return _normalize_address(address)


def gps_test(key_file=None):
    """
    检查API密钥是否可用。
    Check whether the configured API key works.

    :param key_file: key txt file, str/None
    :return: one of the TEST_* return codes, int
    """
    if key_file is None:
        key_file = config.KEY_FILE
    api_key_dict = load_api_key(key_file)
    if not api_key_dict:
        logger.warning("You have not set your API key and secret key.")
        return TEST_NO_KEY_FILE
    if not api_key_is_valid(api_key_dict):
        logger.warning("You should save your API key with the given format in %s",
                       key_file)
        return TEST_BAD_KEY_FORMAT

    api_key = api_key_dict["api_key"]
    secret_key = api_key_dict["secret_key"]
    for latitude, longitude in ((38.901859, -77.026584), (39.989469, 116.305961)):
        gps_info = {"GPSLatitude": latitude, "GPSLongitude": longitude}
        address = get_address_from_gps(gps_info, api_key, secret_key)
        logger.info("API invoking result: %s", address)
        if address is None:
            logger.warning("API invoking error, please check the network "
                           "connection or verify your API key.")
            return TEST_INVOKE_ERROR
    return TEST_SUCCESS
