#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
页面之间共享的辅助代码。
Helpers shared between the pages.
"""

from PyQt5.QtWidgets import QSizePolicy

from core.queries import get_cities, get_districts, get_provinces, sort_query_result

from ..session import SESSION
from ..widgets import ClassImage

# 下拉框中代表"不限"的取值。
# The combo box entry standing for "any".
ANY_PLACE = "None"


class SearchInputError(Exception):
    """
    用户输入的搜索条件不合法。
    The search conditions entered by the user are not valid.
    """


def attach_image_area(page, category, like=True):
    """
    把分类首页的图片区域挂载到页面底部。
    Attach the image area of a category index page to the bottom of a page.

    四个分类首页各自重复了这12行控件装配代码。
    Each of the four category index pages carried its own copy of these twelve
    lines of widget plumbing.

    :param page: page holding a "verticalLayout" layout, QWidget
    :param category: category to display, Category
    :param like: whether the "Like" action is available, bool
    :return: the attached image area, ClassImage
    """
    image_area = ClassImage(category, like=like)
    size_policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    size_policy.setHorizontalStretch(0)
    size_policy.setVerticalStretch(0)
    size_policy.setHeightForWidth(image_area.sizePolicy().hasHeightForWidth())
    image_area.setSizePolicy(size_policy)
    image_area.setObjectName("image_area")
    page.verticalLayout.addWidget(image_area)
    page.verticalLayout.setStretch(0, 0)
    page.verticalLayout.setStretch(1, 0)
    page.verticalLayout.setStretch(2, 1)
    return image_area


class PlaceFilterMixin(object):
    """
    省份/城市/城区三级联动下拉框。
    The cascading province/city/district combo boxes.

    地点页面和综合搜索页面各自实现了一份完全相同的联动逻辑。
    The place page and the combined search page each had an identical copy of
    this cascading logic.
    """

    def setup_place_filter(self):
        """
        初始化下拉框并绑定联动动作。
        Fill the combo boxes and connect the cascading actions.

        :return None:
        """
        self.comboBox_province.activated.connect(self.query_city)
        self.comboBox_city.activated.connect(self.query_district)
        self.reload_places()

    def reload_places(self):
        """
        重新加载省份列表。
        Reload the list of provinces.

        :return None:
        """
        provinces = sort_query_result(get_provinces(SESSION.cursor))
        current = self.comboBox_province.currentText()
        self.comboBox_province.clear()
        self.comboBox_province.addItems([ANY_PLACE] + provinces)
        index = self.comboBox_province.findText(current)
        if index >= 0:
            self.comboBox_province.setCurrentIndex(index)

    def query_city(self):
        """
        根据选中的省份填充城市下拉框。
        Fill the city combo box from the selected province.

        :return None:
        """
        province = self.comboBox_province.currentText()
        if province == ANY_PLACE:
            cities = []
        else:
            cities = sort_query_result(get_cities(SESSION.cursor, province))
        self.comboBox_city.clear()
        self.comboBox_city.addItems([ANY_PLACE] + cities)
        # 省份变化后原有的城区已经不再适用，必须一并清空。
        # The districts of the previous city no longer apply once the province
        # changes and have to be cleared as well.
        self.query_district()

    def query_district(self):
        """
        根据选中的城市填充城区下拉框。
        Fill the district combo box from the selected city.

        :return None:
        """
        city = self.comboBox_city.currentText()
        if city == ANY_PLACE:
            districts = []
        else:
            districts = sort_query_result(get_districts(SESSION.cursor, city))
        self.comboBox_district.clear()
        self.comboBox_district.addItems([ANY_PLACE] + districts)

    def place_selection(self):
        """
        获取当前选中的省份、城市和城区。
        Get the selected province, city and district.

        :return: province, city and district, (str, str, str)
        """
        return (self.comboBox_province.currentText(),
                self.comboBox_city.currentText(),
                self.comboBox_district.currentText())
