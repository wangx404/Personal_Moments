#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试用的公共夹具。
Fixtures shared by the tests.
"""

import os
import sys

# Qt需要在导入之前就知道使用无显示器的平台插件。
# Qt has to know before it is imported that it should use the headless
# platform plugin.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from core import config, db  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """
    把应用的数据目录指向临时目录。
    Point the data directories of the application at a temporary directory.

    :param tmp_path: temporary directory, pathlib.Path
    :param monkeypatch: pytest patching helper
    :return: the temporary root directory, pathlib.Path
    """
    record_dir = tmp_path / "record"
    output_dir = tmp_path / "IMAGE"
    record_dir.mkdir()
    output_dir.mkdir()
    monkeypatch.setattr(config, "RECORD_DIR", record_dir)
    monkeypatch.setattr(config, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(config, "DATABASE_FILE", record_dir / "info.db")
    monkeypatch.setattr(config, "KEY_FILE", record_dir / "key_file.txt")
    monkeypatch.setattr(config, "FEATURE_CSV_FILE",
                        record_dir / "feature_centers.csv")
    monkeypatch.setattr(config, "FACE_NUMBER_FILE", record_dir / "face_numbers.txt")
    monkeypatch.setattr(config, "FACE_NAME_FILE", record_dir / "face_names.txt")
    monkeypatch.setattr(config, "THING_NAME_FILE", record_dir / "thing_names.txt")
    return tmp_path


@pytest.fixture
def conn(data_dir):
    """
    连接到一个空的临时数据库。
    Connect to an empty temporary database.

    :param data_dir: temporary data directory, pathlib.Path
    :return: database connection, sqlite3.Connection
    """
    connection = db.connect()
    yield connection
    connection.close()


@pytest.fixture
def cursor(conn):
    """
    临时数据库的游标。
    A cursor on the temporary database.

    :param conn: database connection, sqlite3.Connection
    :return: cursor, sqlite3.Cursor
    """
    return conn.cursor()


def make_image(path, color=(10, 20, 30), size=(24, 18), exif=None):
    """
    生成一张用于测试的图片。
    Create an image to be used by a test.

    :param path: file path, str/pathlib.Path
    :param color: fill colour, tuple
    :param size: image size, tuple
    :param exif: exif block to embed, PIL.Image.Exif/None
    :return: the file path, str
    """
    path = str(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    image = Image.new("RGB", size, color)
    if exif is None:
        image.save(path)
    else:
        image.save(path, exif=exif)
    return path


@pytest.fixture
def photo_dir(tmp_path):
    """
    生成一个包含若干图片的输入目录。
    Create an input directory holding a few images.

    :param tmp_path: temporary directory, pathlib.Path
    :return: the directory holding the images, pathlib.Path
    """
    directory = tmp_path / "photos"
    make_image(directory / "one.jpg", (200, 10, 10))
    make_image(directory / "nested" / "two.jpg", (10, 200, 10))
    # 带有单引号的文件名会破坏拼接出来的SQL语句。
    # A file name with a single quote breaks concatenated SQL statements.
    make_image(directory / "it's a photo.jpg", (10, 10, 200))
    (directory / "notes.txt").write_text("not an image", encoding="utf-8")
    return directory
