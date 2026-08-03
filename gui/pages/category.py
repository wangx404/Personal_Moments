#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分类页面。
Category pages.

每个分类页面都由三个子页面组成：首页（列出所有子类）、子类图片页和搜索结果页。原代码
为日期/地点/人物/标签各写了一个几乎相同的QStackedWidget子类，共约150行重复代码；
这里由CategoryStack统一实现，具体的分类只需要提供自己的首页。
Every category page consists of three sub pages: the index listing the
subclasses, the images of one subclass and the search results. The original
code had one nearly identical QStackedWidget subclass per category, about 150
duplicated lines. ``CategoryStack`` implements all of it once and a category
only has to supply its own index page.
"""

import logging

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QMessageBox, QStackedWidget, QWidget

from core.categories import DATE, PEOPLE, PLACE, THING
from core.queries import date_search, people_search, place_search, thing_search
from pyui.dateArea import Ui_Form as _DateHome
from pyui.peopleArea import Ui_Form as _PeopleHome
from pyui.placeArea import Ui_Form as _PlaceHome
from pyui.thingArea import Ui_Form as _ThingHome

from ..session import SESSION
from ..widgets import SearchImage
from .common import PlaceFilterMixin, SearchInputError, attach_image_area

logger = logging.getLogger(__name__)

HOME_INDEX = 0
SUBCLASS_INDEX = 1
SEARCH_INDEX = 2


class CategoryStack(QStackedWidget):
    """
    一个分类的三个子页面及其切换逻辑。
    The three sub pages of a category and the navigation between them.
    """

    def __init__(self, category, home, parent=None):
        """
        :param category: category shown by this page, Category
        :param home: index page of the category, QWidget
        :param parent: parent widget, QWidget/None
        """
        super(CategoryStack, self).__init__(parent)
        self.category = category
        self.home = home
        self.subclass_view = SearchImage(category.name, like=True,
                                         delete=category.deletable)
        self.search_view = SearchImage(category.name, like=True, delete=False)
        self.addWidget(self.home)
        self.addWidget(self.subclass_view)
        self.addWidget(self.search_view)

        self.home.pushButton_search.clicked.connect(self.show_search_results)
        self.subclass_view.pushButton_return.clicked.connect(self.show_home)
        self.search_view.pushButton_return.clicked.connect(self.show_home)
        # 原代码忘记为标签页面连接这个信号，因此标签子类根本无法打开。
        # The original code forgot to connect this signal on the thing page, so
        # a thing subclass could not be opened at all.
        self.home.image_area.tableWidget_image.cellDoubleClicked.connect(
            self.show_subclass)

    def reload(self):
        """
        重新加载首页内容。
        Reload the content of the index page.

        :return None:
        """
        SESSION.refresh()
        self.home.image_area.reload()
        if hasattr(self.home, "reload_places"):
            self.home.reload_places()

    def show_home(self):
        """
        返回首页。
        Go back to the index page.

        :return None:
        """
        self.setCurrentIndex(HOME_INDEX)

    def show_subclass(self):
        """
        显示被双击的子类中的图片。
        Show the images of the subclass that was double clicked.

        :return None:
        """
        image_list, subclass_name = self.home.image_area.query_subclass()
        if subclass_name is None:
            return
        if not self.subclass_view.set_images(image_list, subclass_name):
            self._warn_no_result()
            return
        self.setCurrentIndex(SUBCLASS_INDEX)

    def show_search_results(self):
        """
        显示搜索结果。
        Show the search results.

        原代码先切换页面再刷新，因此没有结果时会先看到空白页再被弹窗打回首页。
        The original code switched to the result page before filling it, so an
        empty result first showed a blank page and then bounced back.

        :return None:
        """
        try:
            image_list = self.home.search()
        except SearchInputError as error:
            QMessageBox.warning(self, "Warning", str(error), QMessageBox.Ok,
                                QMessageBox.Ok)
            return
        if not self.search_view.set_images(image_list, "Searching Results"):
            self._warn_no_result()
            return
        self.setCurrentIndex(SEARCH_INDEX)

    def _warn_no_result(self):
        """
        提示没有满足条件的图片。
        Report that no image matches.

        :return None:
        """
        QMessageBox.warning(self, "Warning", "No images satisfy the searching "
                            "condition", QMessageBox.Ok, QMessageBox.Ok)


class DateHome(QWidget, _DateHome):
    """
    日期分类首页。
    Index page of the date category.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(DateHome, self).__init__(parent)
        self.setupUi(self)
        self.dateEdit_end.setDate(QDate.currentDate())
        self.image_area = attach_image_area(self, DATE)

    def search(self):
        """
        按日期区间搜索图片。
        Search images within a date range.

        :return: image files, list
        """
        start_date = self.dateEdit_start.date().toString("yyyy-MM-dd")
        end_date = self.dateEdit_end.date().toString("yyyy-MM-dd")
        if start_date > end_date:
            raise SearchInputError("The start date must not be after the end date")
        return date_search(SESSION.cursor, start_date, end_date)


class PlaceHome(QWidget, _PlaceHome, PlaceFilterMixin):
    """
    地点分类首页。
    Index page of the place category.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(PlaceHome, self).__init__(parent)
        self.setupUi(self)
        self.setup_place_filter()
        self.image_area = attach_image_area(self, PLACE)

    def search(self):
        """
        按省份/城市/城区搜索图片。
        Search images by province/city/district.

        :return: image files, list
        """
        return place_search(SESSION.cursor, *self.place_selection())


class PeopleHome(QWidget, _PeopleHome):
    """
    人物分类首页。
    Index page of the people category.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(PeopleHome, self).__init__(parent)
        self.setupUi(self)
        self.image_area = attach_image_area(self, PEOPLE)

    def search(self):
        """
        按人名搜索图片。
        Search images by person name.

        原实现返回(是否合法, 结果)二元组，调用方必须记住这个约定；现在直接抛出异常。
        The original implementation returned a ``(valid, result)`` pair that
        every caller had to remember. It raises instead.

        :return: image files, list
        """
        p1 = self.lineEdit_p1.text().strip()
        if not p1:
            raise SearchInputError("You should enter a name in the first line")
        return people_search(SESSION.cursor, p1,
                             self.comboBox_logic.currentText(),
                             self.lineEdit_p2.text().strip())


class ThingHome(QWidget, _ThingHome):
    """
    标签分类首页。
    Index page of the thing category.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent widget, QWidget/None
        """
        super(ThingHome, self).__init__(parent)
        self.setupUi(self)
        self.image_area = attach_image_area(self, THING)

    def search(self):
        """
        按标签搜索图片。
        Search images by thing tag.

        原实现读取的是lineEdit_people，而该页面上的控件叫lineEdit_thing。
        The original implementation read ``lineEdit_people``, but the widget on
        this page is called ``lineEdit_thing``.

        :return: image files, list
        """
        return thing_search(SESSION.cursor, self.lineEdit_thing.text().strip())


# 类别到首页控件的映射。新增类别时在此登记它的首页即可。
# Mapping from a category to its index page. Register the index page of a new
# category here.
CATEGORY_PAGES = {
    "Date": DateHome,
    "Place": PlaceHome,
    "People": PeopleHome,
    "Thing": ThingHome,
}


def build_category_page(category, parent=None):
    """
    构造一个分类页面。
    Build the page of a category.

    :param category: category to build the page for, Category
    :param parent: parent widget, QWidget/None
    :return: the category page, CategoryStack
    :raises KeyError: when no index page is registered for the category
    """
    try:
        home_class = CATEGORY_PAGES[category.name]
    except KeyError:
        raise KeyError("No index page registered for category %r"
                       % category.name)
    return CategoryStack(category, home_class(), parent)
