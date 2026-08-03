#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分页显示的图片网格。
A paginated grid of images.

搜索结果页和分类首页各自实现了一套完全相同的分页逻辑：四个翻页按钮的槽函数、页码计算、
索引换算和越界检查，一共重复了约120行。这里把它们提取为一个可以混入QWidget的类。
The search result page and the category index page each carried an identical
copy of the paging logic: the slots of the four paging buttons, the page count,
the index arithmetic and the bounds checks, about 120 duplicated lines. They
are collected here into a mixin that can be combined with a QWidget.
"""

import math

from PyQt5.QtWidgets import QAbstractItemView, QHeaderView, QMessageBox


class PaginatedGridMixin(object):
    """
    为QTableWidget提供分页显示能力。
    Adds paginated display to a QTableWidget.

    使用方法：在构造函数中调用setup_grid和bind_pagination_buttons，并实现
    item_count和create_cell两个方法。
    Usage: call ``setup_grid`` and ``bind_pagination_buttons`` from the
    constructor and implement ``item_count`` and ``create_cell``.
    """

    def setup_grid(self, rows, columns, item_size, extra_row_height=0):
        """
        设置表格的行列数和单元格尺寸。
        Set the number of rows and columns and the size of a cell.

        :param rows: number of rows on one page, int
        :param columns: number of columns on one page, int
        :param item_size: size of one cell in pixels, int
        :param extra_row_height: extra row height, e.g. for a caption, int
        :return None:
        """
        self.row_num = rows
        self.column_num = columns
        self.item_size = item_size
        self.current_page = 0
        self.last_page = 0

        table = self.tableWidget_image
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setRowCount(rows)
        table.setColumnCount(columns)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for row in range(rows):
            table.setRowHeight(row, item_size + extra_row_height)
        for column in range(columns):
            table.setColumnWidth(column, item_size)

    def bind_pagination_buttons(self, first, previous, next_, last):
        """
        为四个翻页按钮绑定动作。
        Connect the four paging buttons to their actions.

        :param first: button jumping to the first page, QPushButton
        :param previous: button jumping to the previous page, QPushButton
        :param next_: button jumping to the next page, QPushButton
        :param last: button jumping to the last page, QPushButton
        :return None:
        """
        first.clicked.connect(self.show_first_page)
        previous.clicked.connect(self.show_previous_page)
        next_.clicked.connect(self.show_next_page)
        last.clicked.connect(self.show_last_page)

    @property
    def page_size(self):
        """
        每页显示的图片数量。
        Number of images shown on one page.

        :return: page size, int
        """
        return self.row_num * self.column_num

    def item_count(self):
        """
        当前需要显示的条目总数。
        The total number of entries to display.

        :return: entry count, int
        """
        raise NotImplementedError

    def create_cell(self, index):
        """
        为指定索引的条目创建单元格控件。
        Create the cell widget of the entry at a given index.

        :param index: entry index, int
        :return: cell widget, QWidget
        """
        raise NotImplementedError

    def grid_index(self, row, column):
        """
        将单元格坐标换算为条目索引。
        Turn cell coordinates into an entry index.

        :param row: row index on the current page, int
        :param column: column index on the current page, int
        :return: entry index, int
        """
        return self.current_page * self.page_size + row * self.column_num + column

    def index_is_valid(self, index):
        """
        判断条目索引是否有效。表格中总有一些空白单元格可以被点击。
        Tell whether an entry index is valid. A page always contains empty
        cells that can still be clicked.

        :param index: entry index, int
        :return: whether the index points at an entry, bool
        """
        return 0 <= index < self.item_count()

    def recalculate_pages(self, keep_page=False):
        """
        根据条目数量重新计算页数。
        Recompute the number of pages from the entry count.

        :param keep_page: whether to stay on the current page, bool
        :return None:
        """
        count = self.item_count()
        self.last_page = max(0, math.ceil(count / self.page_size) - 1)
        if not keep_page:
            self.current_page = 0
        self.current_page = min(self.current_page, self.last_page)

    def show_first_page(self):
        """
        跳转到第一页。
        Jump to the first page.

        :return None:
        """
        self._go_to_page(0, "Current page is already the first page")

    def show_previous_page(self):
        """
        跳转到上一页。
        Jump to the previous page.

        :return None:
        """
        self._go_to_page(self.current_page - 1,
                         "Current page is already the first page")

    def show_next_page(self):
        """
        跳转到下一页。
        Jump to the next page.

        :return None:
        """
        self._go_to_page(self.current_page + 1,
                         "Current page is already the last page")

    def show_last_page(self):
        """
        跳转到最后一页。
        Jump to the last page.

        :return None:
        """
        self._go_to_page(self.last_page, "Current page is already the last page")

    def _go_to_page(self, page, notice):
        """
        切换到指定页面，越界时给出提示。
        Switch to a page, showing a notice when it is out of range.

        :param page: target page index, int
        :param notice: message shown when the page does not exist, str
        :return None:
        """
        if page < 0 or page > self.last_page or page == self.current_page:
            QMessageBox.information(self, "Notice", notice, QMessageBox.Ok,
                                    QMessageBox.Ok)
            return
        self.current_page = page
        self.render_page()

    def update_page_index(self):
        """
        更新页码标签。
        Update the page index label.

        :return None:
        """
        self.label_page_index.setText(" %d / %d " % (self.current_page + 1,
                                                     self.last_page + 1))

    def render_page(self):
        """
        绘制当前页面。
        Draw the current page.

        :return None:
        """
        self.update_page_index()
        table = self.tableWidget_image
        for row in range(self.row_num):
            for column in range(self.column_num):
                index = self.grid_index(row, column)
                if self.index_is_valid(index):
                    widget = self.create_cell(index)
                else:
                    widget = self.create_empty_cell()
                table.setCellWidget(row, column, widget)
        table.verticalScrollBar().setSliderPosition(0)

    def create_empty_cell(self):
        """
        创建占位用的空单元格。
        Create the placeholder widget of an empty cell.

        :return: cell widget, QWidget
        """
        from PyQt5.QtWidgets import QLabel
        return QLabel()
