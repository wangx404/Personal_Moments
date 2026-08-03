#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
应用的全局配置：路径与可调参数。
Global configuration of the application: paths and tunable parameters.

所有路径都相对于项目根目录（而不是当前工作目录），因此可以在任意目录中启动应用。
All paths are resolved relative to the project root rather than the current
working directory, so the application can be started from anywhere.

每个路径都可以通过环境变量覆盖，这使得测试和多用户部署成为可能。
Every path can be overridden with an environment variable, which makes tests
and multi-user deployments possible.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _path_from_env(variable, default):
    """
    读取环境变量中的路径，如果不存在则使用默认值。
    Read a path from an environment variable, falling back to a default.

    :param variable: environment variable name, str
    :param default: default path used when the variable is not set, Path
    :return: resolved path, Path
    """
    value = os.environ.get(variable)
    if not value:
        return default
    return Path(value).expanduser().resolve()


# 数据目录：数据库、密钥文件和人脸记录。
# Data directory: database, key file and face records.
RECORD_DIR = _path_from_env("PERSONAL_MOMENTS_RECORD_DIR", PROJECT_ROOT / "record")
# 输出目录：分类后的图片链接。
# Output directory: image links of sorted images.
OUTPUT_DIR = _path_from_env("PERSONAL_MOMENTS_OUTPUT_DIR", PROJECT_ROOT / "IMAGE")
# 静态资源目录。
# Static asset directories.
ICON_DIR = _path_from_env("PERSONAL_MOMENTS_ICON_DIR", PROJECT_ROOT / "icon")
MODEL_DIR = _path_from_env("PERSONAL_MOMENTS_MODEL_DIR", PROJECT_ROOT / "model")

DATABASE_FILE = RECORD_DIR / "info.db"
KEY_FILE = RECORD_DIR / "key_file.txt"
FEATURE_CSV_FILE = RECORD_DIR / "feature_centers.csv"
FACE_NUMBER_FILE = RECORD_DIR / "face_numbers.txt"
FACE_NAME_FILE = RECORD_DIR / "face_names.txt"
THING_NAME_FILE = RECORD_DIR / "thing_names.txt"

# 人脸特征向量的维度（由dlib的识别模型决定）。
# Dimension of a face feature vector (fixed by the dlib recognition model).
FEATURE_DIM = 128
# 人脸聚类的距离阈值（欧氏距离）。KNN_THRESHOLD.md中的实验表明距离平方0.3的聚类效果
# 最好，对应的欧氏距离为sqrt(0.3)≈0.55，与dlib官方推荐的0.6也基本一致。
# Distance threshold (euclidean) used for face clustering. The experiment in
# KNN_THRESHOLD.md found a squared distance of 0.3 to work best, which is a
# euclidean distance of sqrt(0.3) ~ 0.55, close to the 0.6 dlib recommends.
FACE_DISTANCE_THRESHOLD = 0.55
# 人脸检测方法："dlib"（快）或"dlib_cnn"（准确但没有GPU时很慢）。
# Face detection method: "dlib" (fast) or "dlib_cnn" (accurate but very slow
# without a GPU).
FACE_DETECT_METHOD = "dlib"

# 建立图片链接的默认方式。
# Default way of putting a sorted image into its output directory.
LINK_METHOD = "softlink"

# 腾讯地图API对个人开发者限制QPS=5，因此两次请求之间至少间隔0.2秒。
# The Tencent map API limits personal developers to 5 queries per second, so
# consecutive requests are spaced by at least 0.2 seconds.
GEOCODER_MIN_INTERVAL = 0.2
# 网络请求超时时间，避免处理线程被永久挂起。
# Network timeout, so that a worker is never blocked forever.
GEOCODER_TIMEOUT = 10.0

# 缩略图边长与每页显示的行列数。
# Thumbnail size and the number of rows/columns shown on one page.
THUMBNAIL_SIZE = 200
SEARCH_PAGE_ROWS = 5
SEARCH_PAGE_COLUMNS = 4
CLASS_PAGE_ROWS = 4
CLASS_PAGE_COLUMNS = 4


def ensure_directories():
    """
    创建应用运行所必需的目录。
    Create the directories the application needs in order to run.

    :return None:
    """
    for directory in (RECORD_DIR, OUTPUT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def icon_path(name):
    """
    获取图标文件的完整路径。
    Get the full path of an icon file.

    :param name: icon file name, str
    :return: icon path, str
    """
    return str(ICON_DIR / name)


def model_path(name):
    """
    获取模型文件的完整路径。
    Get the full path of a model file.

    :param name: model file name, str
    :return: model path, str
    """
    return str(MODEL_DIR / name)
