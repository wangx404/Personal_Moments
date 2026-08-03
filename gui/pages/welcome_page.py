#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
欢迎页面。
The welcome page.
"""

from PyQt5.QtWidgets import QWidget

from pyui.welcomeArea import Ui_Form as _WelcomeForm


class WelcomePage(QWidget, _WelcomeForm):
    """
    打开应用后显示的欢迎页面。
    The page shown right after the application starts.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(WelcomePage, self).__init__(parent)
        self.setupUi(self)
