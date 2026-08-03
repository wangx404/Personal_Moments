#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
关于页面。
The about page.
"""

from PyQt5.QtWidgets import QWidget

from pyui.aboutArea import Ui_Form as _AboutForm


class AboutPage(QWidget, _AboutForm):
    """
    显示作者信息。
    Shows information about the author.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(AboutPage, self).__init__(parent)
        self.setupUi(self)
