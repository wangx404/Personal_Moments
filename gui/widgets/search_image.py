#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
显示搜索结果或子类图片的页面。
The page that shows search results or the images of a subclass.
"""

import logging
import os

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QLabel, QMenu, QMessageBox,
                             QWidget)

from core import config
from core.categories import get_category
from core.queries import remove_image_from_subclass
from pyui.searchImageArea import Ui_Form as _SearchImage

from ..session import SESSION
from .image_viewer import ImageViewer
from .paginated_grid import PaginatedGridMixin

logger = logging.getLogger(__name__)


class SearchImage(QWidget, _SearchImage, PaginatedGridMixin):
    """
    以网格形式分页显示一组图片。
    Shows a set of images as a paginated grid.
    """

    def __init__(self, category_name=None, like=False, delete=False, parent=None):
        """
        :param category_name: category the images belong to, str/None
        :param like: whether the "Like" action is available, bool
        :param delete: whether the "Delete" action is available, bool
        :param parent: parent widget, QWidget/None
        """
        super(SearchImage, self).__init__(parent)
        self.setupUi(self)
        self.category_name = category_name
        # 子类名称在每次从首页进入时更新。
        # The subclass name is updated every time the page is entered.
        self.subclass_name = None
        self.like_enabled = like
        self.delete_enabled = delete
        self.image_list = []

        self.setup_grid(config.SEARCH_PAGE_ROWS, config.SEARCH_PAGE_COLUMNS,
                        config.THUMBNAIL_SIZE)
        self.bind_pagination_buttons(self.pushButton_fisrt,
                                     self.pushButton_previous,
                                     self.pushButton_next,
                                     self.pushButton_last)
        self.pushButton_return.setIcon(QIcon(config.icon_path("return.png")))
        self.image_viewer = None

        self.tableWidget_image.customContextMenuRequested.connect(self.choose_action)
        self.tableWidget_image.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.tableWidget_image.cellDoubleClicked.connect(self.show_origin_image)

    def item_count(self):
        """
        当前显示的图片数量。
        The number of images currently displayed.

        :return: image count, int
        """
        return len(self.image_list)

    def create_cell(self, index):
        """
        创建显示缩略图的单元格。
        Create the cell showing one thumbnail.

        :param index: image index, int
        :return: cell widget, QWidget
        """
        icon = QPixmap(self.image_list[index])
        icon = icon.scaled(self.item_size, self.item_size, Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        label.setPixmap(icon)
        label.setToolTip(self.image_list[index])
        return label

    def set_images(self, image_list, subclass_name=None):
        """
        设置需要显示的图片列表。
        Set the list of images to display.

        :param image_list: image files, list/None
        :param subclass_name: name of the subclass being shown, str/None
        :return: whether there is anything to display, bool
        """
        self.image_list = list(image_list or [])
        self.subclass_name = subclass_name
        if not self.image_list:
            return False
        self.update_page_name()
        self.recalculate_pages()
        self.render_page()
        return True

    def update_page_name(self):
        """
        显示当前子类的名称。
        Show the name of the current subclass.

        :return None:
        """
        if self.subclass_name is None:
            return
        self.label_page_name.setText(self.subclass_name)

    def selected_indexes(self):
        """
        获取选中图片在整个列表中的索引。
        Get the indexes of the selected images inside the whole list.

        :return: entry indexes, list
        """
        indexes = []
        for item_index in self.tableWidget_image.selectedIndexes():
            index = self.grid_index(item_index.row(), item_index.column())
            if self.index_is_valid(index):
                indexes.append(index)
        return indexes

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
        delete_action = menu.addAction("Delete")
        delete_action.setEnabled(self.delete_enabled)

        action = menu.exec_(self.tableWidget_image.mapToGlobal(position))
        indexes = self.selected_indexes()
        if not indexes:
            return
        if action == like_action:
            self.like_images(indexes)
        elif action == delete_action:
            self.delete_images(indexes)

    def like_images(self, indexes):
        """
        为图片添加喜欢记录。
        Mark images as liked.

        :param indexes: entry indexes, list
        :return None:
        """
        QMessageBox.information(self, "Notice",
                                "This function has not been implemented yet.",
                                QMessageBox.Ok, QMessageBox.Ok)

    def delete_images(self, indexes):
        """
        将选中的图片从当前子类中移除（不删除原始图片）。
        Remove the selected images from the current subclass without touching
        the original files.

        原实现按选中格子的数量递减计数，越界的空白格子也会被计算在内，之后又从列表中
        删除文件，导致图片数量与列表长度不一致，翻页后开始显示错误的图片。
        The original implementation decremented the counter by the number of
        selected cells, including the empty ones beyond the end of the list, and
        then removed the files from the list as well. The count and the list
        drifted apart and the following pages showed the wrong images.

        :param indexes: entry indexes, list
        :return None:
        """
        if self.subclass_name is None or self.category_name is None:
            logger.warning("Deleting is only possible inside a subclass.")
            return
        if len(indexes) > 1:
            choice = QMessageBox.warning(
                self, "Warning", "Do you really want to delete these images?",
                QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel)
            if choice == QMessageBox.Cancel:
                return

        deleted = []
        for index in indexes:
            image_file = self.image_list[index]
            try:
                link_name = remove_image_from_subclass(
                    SESSION.cursor, self.category_name, self.subclass_name,
                    image_file)
            except Exception:
                logger.exception("Cannot remove %s from %s", image_file,
                                 self.subclass_name)
                continue
            SESSION.commit()
            deleted.append(image_file)
            self._remove_link(link_name)

        if not deleted:
            return
        remaining = [image for image in self.image_list if image not in set(deleted)]
        self.image_list = remaining
        self.recalculate_pages(keep_page=True)
        self.render_page()

    def _remove_link(self, link_name):
        """
        删除子类目录中对应的图片链接。
        Delete the image link inside the subclass directory.

        :param link_name: name of the link file, str/None
        :return None:
        """
        if not link_name:
            return
        category = get_category(self.category_name)
        root = category.links[0].root
        link_path = os.path.join(str(config.OUTPUT_DIR), root,
                                 self.subclass_name, link_name)
        try:
            os.remove(link_path)
        except OSError as error:
            logger.warning("Cannot remove %s: %s", link_path, error)

    def show_origin_image(self, row, column):
        """
        在新窗口中显示原始尺寸的图片。
        Show the image at its original size in a new window.

        :param row: row index, int
        :param column: column index, int
        :return None:
        """
        index = self.grid_index(row, column)
        if not self.index_is_valid(index):
            return
        if self.image_viewer is None:
            self.image_viewer = ImageViewer()
        self.image_viewer.image_file = self.image_list[index]
        self.image_viewer.display()
        self.image_viewer.show()
        self.image_viewer.raise_()
