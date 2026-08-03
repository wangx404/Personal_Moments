#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Wed May 15 16:20:09 2019
@author: wangxin

通用工具函数：图片遍历、命名、校验和、链接建立以及密钥文件读写。
General helpers: traversing images, naming, checksums, link creation and
reading/writing the API key file.
"""

import hashlib
import logging
import os
import random
import shutil

from PIL import Image

from core import config

logger = logging.getLogger(__name__)

# 读取md5时的分块大小，避免将整张图片读入内存。
# Chunk size used when hashing, so a whole image is never held in memory.
_HASH_CHUNK_SIZE = 1024 * 1024

# 建立链接的所有可选方式。
# Every supported way of putting an image into its output directory.
LINK_METHODS = ("softlink", "hardlink", "copy", "move")


def image_format(image_file):
    """
    获取图像文件的格式，如果文件不是图片则返回None。
    Get the format of an image file, or None when the file is not an image.

    原代码使用标准库的imghdr模块，该模块在Python 3.11中被废弃并已在3.13中移除，
    因此这里改用Pillow：它只读取文件头，速度与imghdr相当，且支持更多格式。
    The original code used the standard library ``imghdr`` module, which was
    deprecated in Python 3.11 and removed in 3.13. Pillow is used instead: it
    only reads the file header, so it is just as fast and supports more
    formats.

    :param image_file: image file path, str
    :return: lower case format name (e.g. "jpeg"), str/None
    """
    try:
        with Image.open(image_file) as image:
            image_format_name = image.format
    except Exception:
        return None
    if image_format_name is None:
        return None
    return image_format_name.lower()


def is_image(image_file):
    """
    判断文件是否为图片。
    Tell whether a file is an image.

    :param image_file: file path, str
    :return: whether the file is an image, bool
    """
    return image_format(image_file) is not None


def has_exif(image_file):
    """
    判断图片格式是否可能包含EXIF信息。
    Tell whether an image format can carry EXIF information.

    :param image_file: image file path, str
    :return: whether the format supports EXIF, bool
    """
    return image_format(image_file) in ("jpeg", "tiff", "mpo", "webp", "heif")


def get_all_images(input_dir):
    """
    遍历获取输入文件夹内的所有图像文件。
    Traverse a directory to get all the images in it.

    :param input_dir: input directory, str
    :return image_list: sorted image file list, list
    """
    image_list = []
    for dir_path, _dir_names, file_names in os.walk(input_dir):
        for file_name in sorted(file_names):
            image_file = os.path.join(dir_path, file_name)
            if is_image(image_file):
                image_list.append(image_file)
    return image_list


def remove_processed_image(image_list, image_list_processed):
    """
    将已处理的图片从待处理的图片列表中移除。
    Remove already processed images from the list of images to process.

    原实现把列表转成集合再转回列表，返回顺序是随机的；这里保持输入顺序。
    The original implementation round-tripped through a set and therefore
    returned the images in an arbitrary order. The input order is kept here.

    :param image_list: image files to be processed, list
    :param image_list_processed: image files already processed, list
    :return: unprocessed image files, list
    """
    processed = set(image_list_processed)
    return [image_file for image_file in image_list if image_file not in processed]


def random_rename(image_name):
    """
    通过在图片名后追加随机数字的方式更改图片文件名称。
    Rename an image by appending a random number to its name.

    原格式"%4d"使用空格补齐，会生成"IMG_   7.jpg"这样带空格的文件名。
    The original ``"%4d"`` format pads with spaces and produced names such as
    ``"IMG_   7.jpg"``.

    :param image_name: origin image name, str
    :return: new image name, str
    """
    prefix, suffix = os.path.splitext(image_name)
    return "%s_%04d%s" % (prefix, random.randint(0, 9999), suffix)


def unique_image_path(directory, image_name, attempts=100):
    """
    在目标文件夹中为图片找到一个尚未被占用的名称。
    Find a name for an image that is not taken yet in the target directory.

    原代码只检查一次同名文件，重命名后仍可能与已有文件冲突，导致链接创建失败。
    The original code checked for a clash only once, so the randomly renamed
    file could still collide with an existing one and fail to be linked.

    :param directory: target directory, str
    :param image_name: preferred image name, str
    :param attempts: how many random names to try, int
    :return: (full path, chosen name), (str, str)
    :raises RuntimeError: when no free name was found
    """
    candidate = os.path.join(directory, image_name)
    if not os.path.lexists(candidate):
        return candidate, image_name
    for _attempt in range(attempts):
        new_name = random_rename(image_name)
        candidate = os.path.join(directory, new_name)
        if not os.path.lexists(candidate):
            return candidate, new_name
    raise RuntimeError("Cannot find a free name for %s in %s"
                       % (image_name, directory))


def load_lines(txt_file):
    """
    读取文本文件中的非空行。
    Read the non empty lines of a text file.

    :param txt_file: txt file, str
    :return: lines, list
    """
    if not os.path.exists(txt_file):
        return []
    with open(txt_file, "r", encoding="utf-8") as text_source:
        return [line.strip() for line in text_source if line.strip()]


def save_lines(txt_file, lines):
    """
    将若干行写入文本文件。
    Write lines into a text file.

    原代码没有指定编码，中文人名在部分平台上会变成乱码。
    The original code did not specify an encoding, so Chinese names turned into
    mojibake on some platforms.

    :param txt_file: txt file, str
    :param lines: lines to write, list
    :return None:
    """
    os.makedirs(os.path.dirname(str(txt_file)) or ".", exist_ok=True)
    with open(txt_file, "w", encoding="utf-8") as text_target:
        text_target.writelines("%s\n" % line for line in lines)


def calculate_md5(image_file):
    """
    计算图片文件的md5值作为唯一标识符。
    Calculate the md5 of an image file, used as its identifier.

    原实现不关闭文件句柄，并且一次性把整张图片读入内存。
    The original implementation never closed the file handle and read the whole
    image into memory at once.

    :param image_file: image file, str
    :return: md5 value, str
    """
    digest = hashlib.md5()
    with open(image_file, "rb") as image:
        for chunk in iter(lambda: image.read(_HASH_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_image_link(src_image, dst_image, method=None):
    """
    根据method对图片进行操作处理（复制，移动，建立软链接，建立硬链接）。
    Copy/move/symlink/hardlink a source image to its target location.

    软链接使用绝对路径，否则从其他目录打开链接时会失效。
    Symbolic links use an absolute source path; a relative one breaks as soon
    as the link is opened from another directory.

    :param src_image: source image file, str
    :param dst_image: target image file, str
    :param method: one of LINK_METHODS, str/None (default: config.LINK_METHOD)
    :return None:
    :raises ValueError: when the method is unknown
    """
    if method is None:
        method = config.LINK_METHOD
    if method not in LINK_METHODS:
        raise ValueError("Unknown link method %r, expected one of %s"
                         % (method, ", ".join(LINK_METHODS)))
    os.makedirs(os.path.dirname(dst_image) or ".", exist_ok=True)
    if method == "softlink":
        os.symlink(os.path.abspath(src_image), dst_image)
    elif method == "hardlink":
        os.link(src_image, dst_image)
    elif method == "copy":
        shutil.copy(src_image, dst_image)
    else:
        shutil.move(src_image, dst_image)


def load_api_key(key_file=None):
    """
    从文本文件中加载API秘钥。
    Load the API key and secret key from a text file.

    原实现在文件缺失、存在空行或者数值中包含冒号时都会抛出异常。
    The original implementation raised on a missing file, on a blank line and
    whenever a value itself contained a colon.

    :param key_file: txt file containing the API key, str/None
    :return: key name to value mapping, dict
    """
    if key_file is None:
        key_file = config.KEY_FILE
    api_key_dict = dict()
    if not os.path.exists(key_file):
        # 调用方会自行决定如何提示用户，这里只记录调试信息。
        # Callers decide how to tell the user, so only a debug note is logged.
        logger.debug("API key file %s does not exist.", key_file)
        return api_key_dict
    with open(key_file, "r", encoding="utf-8") as key_source:
        for line in key_source:
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            name, value = line.split(":", 1)
            api_key_dict[name.strip()] = value.strip()
    return api_key_dict


def save_api_key(key_file, key, secret_key):
    """
    将API秘钥保存至文本文件中。
    Save the API key and secret key into a text file.

    :param key_file: txt file containing the API key, str
    :param key: API key, str
    :param secret_key: API secret key, str
    :return None:
    """
    os.makedirs(os.path.dirname(str(key_file)) or ".", exist_ok=True)
    with open(key_file, "w", encoding="utf-8") as key_target:
        key_target.write("api_key:%s\n" % key)
        key_target.write("secret_key:%s\n" % secret_key)


def api_key_is_valid(api_key_dict):
    """
    判断密钥字典是否已经被正确填写。
    Tell whether the key dictionary has actually been filled in.

    :param api_key_dict: key name to value mapping, dict
    :return: whether both keys are present and filled in, bool
    """
    for name in ("api_key", "secret_key"):
        value = api_key_dict.get(name)
        # 默认的密钥文件中填的是"{your api key}"这样的占位符。
        # The shipped key file contains placeholders such as "{your api key}".
        if not value or "{" in value:
            return False
    return True


def change_dir_name(category_name, old_name, new_name, output_dir=None):
    """
    改变输出目录中子类文件夹的名称。
    Rename the directory of a subclass in the output directory.

    :param category_name: category name (People/Thing), str
    :param old_name: old name, str
    :param new_name: new name, str
    :param output_dir: output directory, str/None
    :return: whether the directory was renamed, bool
    """
    if output_dir is None:
        output_dir = config.OUTPUT_DIR
    old_dir = os.path.join(str(output_dir), category_name, old_name)
    new_dir = os.path.join(str(output_dir), category_name, new_name)
    # 子类可能还没有对应的目录（例如所有链接都创建失败），此时无需重命名。
    # A subclass may have no directory yet, for instance when creating every
    # link failed, and then there is nothing to rename.
    if not os.path.isdir(old_dir):
        logger.warning("Directory %s does not exist, nothing to rename.", old_dir)
        return False
    if os.path.exists(new_dir):
        logger.warning("Directory %s already exists, nothing to rename.", new_dir)
        return False
    os.rename(old_dir, new_dir)
    return True


def change_text_name(category_name, old_name, new_name):
    """
    改变记录在文本文件中的子类名称。
    Change the name of a subclass recorded in a text file.

    :param category_name: category name (People/Thing), str
    :param old_name: old name, str
    :param new_name: new name, str
    :return: whether the name was found and changed, bool
    """
    from .face_utils import load_face_names, save_face_names
    from .thing_utils import load_thing_names, save_thing_names

    if category_name == "People":
        load, save = load_face_names, save_face_names
    else:
        load, save = load_thing_names, save_thing_names

    name_list = load()
    if old_name not in name_list:
        # 名称列表可能与数据库不同步，此时不应让界面崩溃。
        # The name list can be out of sync with the database, and that must not
        # crash the UI.
        logger.warning("%r is not recorded in the %s name file.",
                       old_name, category_name)
        return False
    name_list[name_list.index(old_name)] = new_name
    save(name_list)
    return True
