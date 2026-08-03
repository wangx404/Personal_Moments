#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
API密钥设置页面。
The page for configuring the API keys.
"""

import logging

from PyQt5.QtWidgets import QMessageBox, QWidget

from core import config
from pyui.settingArea import Ui_Form as _SettingForm
from utils.common_utils import load_api_key, save_api_key
from utils.gps_utils import (TEST_BAD_KEY_FORMAT, TEST_INVOKE_ERROR,
                             TEST_NO_KEY_FILE, TEST_SUCCESS, gps_test)

logger = logging.getLogger(__name__)

# 自检结果到提示信息的映射。
# Mapping from a self test result to the message shown to the user.
_TEST_MESSAGES = {
    TEST_SUCCESS: ("Success", "API key and secret key are valid."),
    TEST_INVOKE_ERROR: ("Warning", "API invoking error, please check the "
                                   "network connection or verify your API key."),
    TEST_NO_KEY_FILE: ("Warning", "You have not set your API key and secret key."),
    TEST_BAD_KEY_FORMAT: ("Warning", "You should save your API key with the "
                                     "given format."),
}


class SettingPage(QWidget, _SettingForm):
    """
    保存并验证腾讯位置服务的密钥。
    Save and verify the keys of the Tencent location service.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(SettingPage, self).__init__(parent)
        self.setupUi(self)
        self.pushButton_setting.clicked.connect(self.set_api_key)
        self.pushButton_test.clicked.connect(self.verify_api_key)
        self.load_current_keys()

    def load_current_keys(self):
        """
        把已经保存的密钥回填到输入框中。
        Show the keys that have already been saved.

        原代码从不回读密钥文件，用户无从知道当前保存的是什么。
        The original code never read the key file back, so a user could not tell
        what was currently stored.

        :return None:
        """
        api_key_dict = load_api_key(config.KEY_FILE)
        if not api_key_dict:
            return
        self.lineEdit_key.setText(api_key_dict.get("api_key", ""))
        self.lineEdit_sk.setText(api_key_dict.get("secret_key", ""))

    def set_api_key(self):
        """
        将密钥保存至本地文本文件。
        Save the keys into the local text file.

        :return None:
        """
        key = self.lineEdit_key.text().strip()
        secret_key = self.lineEdit_sk.text().strip()
        if not key or not secret_key:
            QMessageBox.warning(self, "Warning", "Both the API key and the "
                                "secret key are required.", QMessageBox.Ok,
                                QMessageBox.Ok)
            return
        save_api_key(config.KEY_FILE, key, secret_key)
        # 原代码保存后没有任何反馈，用户无法确认操作是否生效。
        # The original code gave no feedback, so the user could not tell whether
        # saving had worked.
        QMessageBox.information(self, "Success", "Keys saved into %s"
                                % config.KEY_FILE, QMessageBox.Ok, QMessageBox.Ok)

    def verify_api_key(self):
        """
        验证密钥是否可用。
        Verify that the keys work.

        :return None:
        """
        result = gps_test(config.KEY_FILE)
        title, information = _TEST_MESSAGES.get(
            result, ("Warning", "Unexpected verification result."))
        QMessageBox.information(self, title, information, QMessageBox.Ok,
                                QMessageBox.Ok)
