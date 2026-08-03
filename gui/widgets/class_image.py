#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
显示某一类别下所有子类的首页。
The index page listing every subclass of a category.
"""

import logging

from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (QAbstractItemView, QInputDialog, QLineEdit, QMenu,
                             QMessageBox, QWidget)

from core import config
from core.queries import group_images, query_subclass, rename_subclass
from pyui.classImageArea import Ui_Form as _ClassImage
from utils.common_utils import change_dir_name, change_text_name

from ..session import SESSION
from .labeled_image import LabeledImage
from .paginated_grid import PaginatedGridMixin

logger = logging.getLogger(__name__)


class ClassImage(QWidget, _ClassImage, PaginatedGridMixin):
    """
    分页显示一个类别下的所有子类及其封面图片。
    Shows every subclass of a category with its cover image, page by page.
    """

    def __init__(self, category, like=False, parent=None):
        """
        原实现用一个name2function字典把表名映射到查询函数，每增加一个类别都要同时
        修改该字典；现在直接由类别注册表驱动。
        The original implementation mapped a table name to a query function
        through a ``name2function`` dictionary that had to be extended for every
        new category. The category registry now drives this directly.

        :param category: category to display, Category
        :param like: whether the "Like" action is available, bool
        :param parent: parent widget, QWidget/None
        """
        super(ClassImage, self).__init__(parent)
        self.setupUi(self)
        self.category = category
        self.like_enabled = like
        self.subclass_list = []

        self.setup_grid(config.CLASS_PAGE_ROWS, config.CLASS_PAGE_COLUMNS,
                        config.THUMBNAIL_SIZE, extra_row_height=20)
        self.set_icons()
        self.bind_pagination_buttons(self.pushButton_first,
                                     self.pushButton_previous,
                                     self.pushButton_next,
                                     self.pushButton_last)

        self.tableWidget_image.customContextMenuRequested.connect(self.choose_action)
        self.tableWidget_image.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.tableWidget_image.setSelectionMode(QAbstractItemView.SingleSelection)

    def set_icons(self):
        """
        为四个翻页按钮设置图标。
        Set the icons of the four paging buttons.

        :return None:
        """
        for button, icon_name in ((self.pushButton_first, "first.png"),
                                  (self.pushButton_previous, "previous.png"),
                                  (self.pushButton_next, "next.png"),
                                  (self.pushButton_last, "last.png")):
            button.setIcon(QIcon(config.icon_path(icon_name)))

    def item_count(self):
        """
        子类数量。
        The number of subclasses.

        :return: subclass count, int
        """
        return len(self.subclass_list)

    def create_cell(self, index):
        """
        创建显示子类封面和名称的单元格。
        Create the cell showing the cover image and the name of a subclass.

        :param index: subclass index, int
        :return: cell widget, QWidget
        """
        _column, value, image_file = self.subclass_list[index]
        return LabeledImage(value, image_file, self.item_size)

    def reload(self):
        """
        重新查询子类列表并刷新显示。
        Query the subclasses again and redraw the page.

        原实现只在构造时查询一次，导入新照片之后必须重启应用才能看到它们。
        The original implementation only queried once, at construction time, so
        the application had to be restarted to see newly imported photos.

        :return None:
        """
        try:
            self.subclass_list = group_images(SESSION.cursor, self.category)
        except Exception:
            logger.exception("Cannot load the subclasses of %s",
                             self.category.name)
            self.subclass_list = []
        self.recalculate_pages(keep_page=True)
        self.render_page()

    def selected_subclass_index(self):
        """
        获取被选中的子类索引及其单元格坐标。
        Get the index of the selected subclass and its cell coordinates.

        :return: index, row and column, (int, int, int)/(None, None, None)
        """
        indexes = self.tableWidget_image.selectedIndexes()
        if not indexes:
            return None, None, None
        row = indexes[-1].row()
        column = indexes[-1].column()
        index = self.grid_index(row, column)
        if not self.index_is_valid(index):
            return None, None, None
        return index, row, column

    def query_subclass(self):
        """
        查询被选中子类下的所有图片。
        Query every image of the selected subclass.

        :return: image files and the subclass name, (list, str)/(None, None)
        """
        index, _row, _column = self.selected_subclass_index()
        if index is None:
            return None, None
        column, value, _cover = self.subclass_list[index]
        return query_subclass(SESSION.cursor, column, value), value

    def choose_action(self, position):
        """
        显示右键菜单并执行选择的动作。
        Show the context menu and run the chosen action.

        :param position: position where the menu was requested, QPoint
        :return None:
        """
        menu = QMenu(self)
        like_action = menu.addAction("Like")
        like_action.setEnabled(self.like_enabled)
        rename_action = menu.addAction("Rename")
        rename_action.setEnabled(self.category.renamable)

        action = menu.exec_(self.tableWidget_image.mapToGlobal(position))
        index, row, column = self.selected_subclass_index()
        if index is None:
            return
        if action == like_action:
            QMessageBox.information(self, "Notice",
                                    "This function has not been implemented yet.",
                                    QMessageBox.Ok, QMessageBox.Ok)
        elif action == rename_action:
            self.rename_selected(index, row, column)

    def _ask_new_name(self, current_name):
        """
        询问用户输入新的子类名称，并校验其合法性。
        Ask the user for a new subclass name and validate it.

        :param current_name: current name of the subclass, str
        :return: the new name, str/None
        """
        new_name, confirmed = QInputDialog.getText(
            self, "Input Dialog", "Please enter new name:", QLineEdit.Normal,
            current_name)
        if not confirmed:
            return None
        new_name = new_name.strip()
        if not new_name:
            message = "You should enter a valid name"
        elif new_name == current_name:
            message = "You should enter a different name"
        elif any(new_name == value for _column, value, _cover in self.subclass_list):
            message = "Same name already exists"
        else:
            return new_name
        QMessageBox.warning(self, "Warning", message, QMessageBox.Ok,
                            QMessageBox.Ok)
        return None

    def rename_selected(self, index, row, column):
        """
        重命名选中的子类。
        Rename the selected subclass.

        :param index: subclass index, int
        :param row: row index of the cell, int
        :param column: column index of the cell, int
        :return None:
        """
        group_column, current_name, cover = self.subclass_list[index]
        new_name = self._ask_new_name(current_name)
        if new_name is None:
            return

        try:
            rename_subclass(SESSION.cursor, self.category.name, group_column,
                            current_name, new_name)
            SESSION.commit()
        except Exception:
            logger.exception("Cannot rename %s to %s", current_name, new_name)
            QMessageBox.warning(self, "Warning", "Renaming failed, see the log "
                                "for details.", QMessageBox.Ok, QMessageBox.Ok)
            return

        change_dir_name(self.category.name, current_name, new_name)
        change_text_name(self.category.name, current_name, new_name)

        # 原代码写的是(self.subclass_list[0], new_name, self.subclass_list[2])，
        # 把整个元组当成了字段，导致列表内容被破坏。
        # The original code wrote
        # ``(self.subclass_list[0], new_name, self.subclass_list[2])``, storing
        # whole tuples as if they were fields and corrupting the list.
        self.subclass_list[index] = (group_column, new_name, cover)
        cell = self.tableWidget_image.cellWidget(row, column)
        if cell is not None and hasattr(cell, "label_text"):
            cell.label_text.setText(new_name)
