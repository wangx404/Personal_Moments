#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
原始尺寸图片的查看窗口。
The window that displays an image at its original size.
"""

import logging
import os

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtGui import QPalette, QPixmap
from PyQt5.QtWidgets import (QAction, QApplication, QLabel, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

logger = logging.getLogger(__name__)


class ImageViewer(QWidget):
    """
    支持缩放的图片查看器。
    An image viewer supporting zoom.
    """

    def __init__(self, image_file=None, parent=None):
        """
        :param image_file: image file path, str/None
        :param parent: parent widget, QWidget/None
        """
        super(ImageViewer, self).__init__(parent)
        self.scale_factor = 1.0
        self.minimum_factor = 0.1
        self.maximum_factor = 10.0
        self.zoom_in_step = 1.25
        self.zoom_out_step = 0.8
        self.ctrl_pressed = False
        self.image_file = image_file
        # 默认使用屏幕75%的面积显示图片。
        # Use 75% of the screen area to display an image by default.
        self.default_ratio = 0.75
        self._calculate_default_size()

        self.imageLabel = QLabel()
        self.imageLabel.setBackgroundRole(QPalette.Base)
        self.imageLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.imageLabel.setAlignment(Qt.AlignCenter)
        self.imageLabel.setScaledContents(True)

        self.scrollArea = QScrollArea()
        self.scrollArea.setBackgroundRole(QPalette.Dark)
        self.scrollArea.setWidget(self.imageLabel)
        self.centerLayout = QVBoxLayout(self)
        # 原代码调用的是addChildWidget，它只是重新指定父对象而不会把控件放进布局，
        # 因此滚动区域从来没有真正参与过布局管理。
        # The original code called addChildWidget, which only reparents a widget
        # instead of putting it into the layout, so the scroll area was never
        # actually managed by the layout.
        self.centerLayout.addWidget(self.scrollArea)
        self.setLayout(self.centerLayout)

        self.action_zoom_out = QAction("", self, shortcut="Ctrl+Down",
                                       triggered=self.zoom_out)
        self.addAction(self.action_zoom_out)
        self.action_zoom_in = QAction("", self, shortcut="Ctrl+Up",
                                      triggered=self.zoom_in)
        self.addAction(self.action_zoom_in)

        self.display()

    def set_window_title(self):
        """
        使用图片文件名作为窗口标题。
        Use the name of the image file as the window title.

        :return None:
        """
        self.setWindowTitle(os.path.basename(self.image_file))

    def _calculate_default_size(self):
        """
        计算显示图片的默认尺寸。
        Calculate the default size used to display an image.

        :return None:
        """
        screen = QApplication.primaryScreen()
        available = (screen.availableGeometry() if screen is not None
                     else QApplication.desktop().availableGeometry())
        self.default_width = max(1, int(available.width() * self.default_ratio))
        self.default_height = max(1, int(available.height() * self.default_ratio))

    def _calculate_size(self, width, height):
        """
        计算不超过默认尺寸的图片显示尺寸。
        Calculate a display size that fits into the default size.

        :param width: image width, int
        :param height: image height, int
        :return: target width and height, (int, int)
        """
        if width <= 0 or height <= 0:
            return self.default_width, self.default_height
        # 小图不应该被放大，因此缩放比例不超过1。
        # A small image should not be blown up, so the ratio never exceeds 1.
        ratio = min(self.default_width / width, self.default_height / height, 1.0)
        self.scale_factor = ratio
        return int(ratio * width), int(ratio * height)

    def _calculate_location(self):
        """
        计算让窗口居中显示的位置。
        Calculate the position that centers the window.

        :return: left and top position, (int, int)
        """
        x_target = (self.default_width * 2 - self.size().width()) // 2
        y_target = (self.default_height * 2 - self.size().height()) // 2
        return max(0, x_target), max(0, y_target)

    def display(self):
        """
        调整窗口尺寸并显示图片。
        Resize the window and display the image.

        :return None:
        """
        if self.image_file is None:
            return
        image = QPixmap(self.image_file)
        if image.isNull():
            logger.warning("Cannot display %s", self.image_file)
            return
        width, height = self._calculate_size(image.width(), image.height())
        self.resize(width, height)
        self.move(*self._calculate_location())
        self.imageLabel.setPixmap(image)
        self.imageLabel.adjustSize()
        self.label_to_center()
        self.set_window_title()

    def label_to_center(self):
        """
        将图片移动到窗口中心。
        Move the image to the center of the window.

        :return None:
        """
        widget_geometry = self.geometry()
        label_geometry = self.imageLabel.geometry()
        x = max(0, (widget_geometry.width() - label_geometry.width()) // 2)
        y = max(0, (widget_geometry.height() - label_geometry.height()) // 2)
        self.imageLabel.move(QPoint(x, y))

    def resizeEvent(self, event):
        """
        窗口尺寸变化时同步调整滚动区域。
        Resize the scroll area together with the window.

        :param event: resize event, QResizeEvent
        :return None:
        """
        super(ImageViewer, self).resizeEvent(event)
        self.scrollArea.resize(self.size())
        self.label_to_center()

    def keyPressEvent(self, event):
        """
        记录Ctrl键被按下。
        Record that Ctrl is pressed.

        :param event: key event, QKeyEvent
        :return None:
        """
        super(ImageViewer, self).keyPressEvent(event)
        if event.key() == Qt.Key_Control:
            self.ctrl_pressed = True

    def keyReleaseEvent(self, event):
        """
        记录Ctrl键被松开。
        Record that Ctrl has been released.

        :param event: key event, QKeyEvent
        :return None:
        """
        super(ImageViewer, self).keyReleaseEvent(event)
        if event.key() == Qt.Key_Control:
            self.ctrl_pressed = False

    def wheelEvent(self, event):
        """
        按住Ctrl滚动鼠标滚轮时缩放图片。
        Zoom the image when the wheel is turned while Ctrl is held.

        :param event: wheel event, QWheelEvent
        :return None:
        """
        super(ImageViewer, self).wheelEvent(event)
        if not self.ctrl_pressed:
            return
        if event.angleDelta().y() > 0:
            self.zoom_in()
        elif event.angleDelta().y() < 0:
            self.zoom_out()

    def zoom_in(self):
        """
        放大图片。
        Zoom the image in.

        原实现用缩小步长来判断是否超过放大上限，因此上限从未生效。
        The original implementation tested the upper bound with the zoom out
        step, so the limit never applied.

        :return None:
        """
        if self.scale_factor * self.zoom_in_step > self.maximum_factor:
            return
        self.scale_image(self.zoom_in_step)

    def zoom_out(self):
        """
        缩小图片。
        Zoom the image out.

        :return None:
        """
        if self.scale_factor * self.zoom_out_step < self.minimum_factor:
            return
        self.scale_image(self.zoom_out_step)

    def scale_image(self, ratio):
        """
        按比例缩放图片。
        Scale the image by a ratio.

        :param ratio: scale ratio, float
        :return None:
        """
        pixmap = self.imageLabel.pixmap()
        if pixmap is None:
            return
        self.scale_factor *= ratio
        self.imageLabel.resize(self.scale_factor * pixmap.size())
        self.label_to_center()
        self.adjust_scroll_bar(self.scrollArea.horizontalScrollBar(), ratio)
        self.adjust_scroll_bar(self.scrollArea.verticalScrollBar(), ratio)

    @staticmethod
    def adjust_scroll_bar(scroll_bar, ratio):
        """
        缩放后调整滚动条的位置。
        Adjust the position of a scroll bar after scaling.

        :param scroll_bar: scroll bar to adjust, QScrollBar
        :param ratio: scale ratio, float
        :return None:
        """
        scroll_bar.setValue(int(ratio * scroll_bar.value()
                                + ((ratio - 1) * scroll_bar.pageStep() / 2)))
