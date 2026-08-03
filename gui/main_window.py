#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
应用主窗口。
The main window of the application.
"""

import logging

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QMainWindow

from core import config
from core import categories as registry
from pyui.mainWindow import Ui_MainWindow

from .pages import (AboutPage, ImportPage, SearchPage, SettingPage,
                    WelcomePage, build_category_page)
from .session import SESSION

logger = logging.getLogger(__name__)

# 侧边栏中每个按钮对应的图标。
# The icon of every button in the side bar.
_BUTTON_ICONS = (("label_date", "date.png"),
                 ("label_place", "place.png"),
                 ("label_people", "people.png"),
                 ("label_thing", "thing.png"),
                 ("label_search", "search.png"),
                 ("label_import", "import.png"),
                 ("label_setting", "setting.png"),
                 ("label_about", "about.png"))


class MainWindow(QMainWindow, Ui_MainWindow):
    """
    包含侧边栏和工作区的主窗口。
    The main window, holding the side bar and the working area.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(MainWindow, self).__init__(parent)
        self.setupUi(self)
        self.set_icons()

        self.current_button = None
        self.pages = dict()
        self.import_page = None
        self._build_pages()
        self._connect_buttons()

    def _build_pages(self):
        """
        构造工作区中的所有页面。
        Build every page of the working area.

        分类页面直接由类别注册表生成，因此注册一个新类别后不需要改动主窗口。
        The category pages are generated from the category registry, so
        registering a new category does not require touching the main window.

        :return None:
        """
        # 欢迎页面位于索引0，它没有对应的侧边栏按钮。
        # The welcome page sits at index 0 and has no side bar button.
        self.workArea.addWidget(WelcomePage())

        for category in registry.CATEGORIES:
            page = build_category_page(category)
            self._add_page(category.name, page)

        self._add_page("Search", SearchPage())
        self.import_page = ImportPage()
        self.import_page.import_finished.connect(self.reload_pages)
        self._add_page("Import", self.import_page)
        self._add_page("Setting", SettingPage())
        self._add_page("About", AboutPage())

    def _add_page(self, name, page):
        """
        把页面加入工作区并记录它的索引。
        Add a page to the working area and remember its index.

        :param name: page name, matching the text of its button, str
        :param page: the page, QWidget
        :return None:
        """
        self.pages[name] = (self.workArea.addWidget(page), page)

    def _connect_buttons(self):
        """
        为侧边栏按钮绑定动作。
        Connect the side bar buttons to their actions.

        :return None:
        """
        for name in self.pages:
            button = getattr(self, "pushButton_%s" % name.lower(), None)
            if button is None:
                logger.debug("No side bar button for page %s", name)
                continue
            button.pressed.connect(
                lambda name=name, button=button: self.show_page(name, button))

    def set_icons(self):
        """
        为侧边栏中的图标设置图片。
        Set the images of the side bar icons.

        :return None:
        """
        self._set_label_icon(self.app_icon, "camera.png")
        for label_name, icon_name in _BUTTON_ICONS:
            label = getattr(self, label_name, None)
            if label is not None:
                self._set_label_icon(label, icon_name)

    @staticmethod
    def _set_label_icon(label, icon_name):
        """
        把图标缩放到标签尺寸后显示。
        Scale an icon to the size of a label and show it.

        :param label: label showing the icon, QLabel
        :param icon_name: icon file name, str
        :return None:
        """
        icon = QPixmap(config.icon_path(icon_name))
        if icon.isNull():
            logger.warning("Cannot load icon %s", icon_name)
            return
        size = label.size()
        label.setPixmap(icon.scaled(size.width(), size.height(),
                                    Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def show_page(self, name, button):
        """
        切换工作区显示的页面。
        Switch the page shown in the working area.

        原实现在再次点击当前按钮时也会调用toggle()，按钮会被弹起而页面不变。
        The original implementation also called ``toggle()`` when the current
        button was pressed again, so the button popped up while the page stayed.

        :param name: page name, str
        :param button: the pressed button, QPushButton
        :return None:
        """
        if self.current_button is not None and self.current_button is not button:
            self.current_button.toggle()
        self.current_button = button

        index, page = self.pages[name]
        # 进入页面时刷新数据，这样刚导入的照片马上就能看到。
        # Refreshing on entry makes freshly imported photos visible right away.
        if hasattr(page, "reload"):
            page.reload()
        self.workArea.setCurrentIndex(index)

    def reload_pages(self):
        """
        重新加载所有支持刷新的页面。
        Reload every page that supports refreshing.

        :return None:
        """
        SESSION.refresh()
        for _index, page in self.pages.values():
            if hasattr(page, "reload"):
                page.reload()

    def closeEvent(self, event):
        """
        关闭应用时停止后台线程并关闭数据库连接。
        Stop the background worker and close the database connection when the
        application is closed.

        :param event: close event, QCloseEvent
        :return None:
        """
        if self.import_page is not None:
            self.import_page.stop()
        SESSION.close()
        super(MainWindow, self).closeEvent(event)
