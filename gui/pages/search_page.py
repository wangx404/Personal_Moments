#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
多条件组合搜索页面。
The page combining several search conditions.
"""

import logging

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QMessageBox, QStackedWidget, QWidget

from core.queries import all_search
from pyui.searchArea import Ui_Form as _SearchHome

from ..session import SESSION
from ..widgets import SearchImage
from .common import PlaceFilterMixin, SearchInputError

logger = logging.getLogger(__name__)


class SearchHome(QWidget, _SearchHome, PlaceFilterMixin):
    """
    搜索条件页面。
    The page holding the search conditions.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(SearchHome, self).__init__(parent)
        self.setupUi(self)
        self.dateEdit_end.setDate(QDate.currentDate())
        self.setup_place_filter()

    def search(self):
        """
        按照所有填写的条件搜索图片。
        Search images with every condition that was filled in.

        :return: image files, list
        """
        start_date = self.dateEdit_start.date().toString("yyyy-MM-dd")
        end_date = self.dateEdit_end.date().toString("yyyy-MM-dd")
        if start_date > end_date:
            raise SearchInputError("The start date must not be after the end date")
        province, city, district = self.place_selection()
        return all_search(SESSION.cursor, start_date, end_date, province, city,
                          district, self.lineEdit_people.text().strip(),
                          self.lineEdit_thing.text().strip())


class SearchPage(QStackedWidget):
    """
    搜索工作区：条件页面与结果页面。
    The search working area: the condition page and the result page.
    """

    HOME_INDEX = 0
    RESULT_INDEX = 1

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(SearchPage, self).__init__(parent)
        self.search_home = SearchHome()
        self.search_view = SearchImage(category_name=None, like=True,
                                       delete=False)
        self.addWidget(self.search_home)
        self.addWidget(self.search_view)

        self.search_home.pushButton_search.clicked.connect(self.show_results)
        self.search_view.pushButton_return.clicked.connect(self.show_home)

    def reload(self):
        """
        重新加载地点下拉框。
        Reload the place combo boxes.

        :return None:
        """
        SESSION.refresh()
        self.search_home.reload_places()

    def show_home(self):
        """
        返回条件页面。
        Go back to the condition page.

        :return None:
        """
        self.setCurrentIndex(self.HOME_INDEX)

    def show_results(self):
        """
        显示搜索结果。
        Show the search results.

        :return None:
        """
        try:
            image_list = self.search_home.search()
        except SearchInputError as error:
            QMessageBox.warning(self, "Warning", str(error), QMessageBox.Ok,
                                QMessageBox.Ok)
            return
        if not self.search_view.set_images(image_list, "Searching Results"):
            QMessageBox.warning(self, "Warning", "No images satisfy the "
                                "searching condition", QMessageBox.Ok,
                                QMessageBox.Ok)
            return
        self.setCurrentIndex(self.RESULT_INDEX)
