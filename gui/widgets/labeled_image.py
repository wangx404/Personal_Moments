#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
带文字标签的图片控件。
An image widget with a caption below it.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

from core import config


class LabeledImage(QWidget):
    """
    上方显示图片、下方显示文字的控件。
    A widget showing an image with a caption underneath.
    """

    def __init__(self, text, image_file, item_size=None, parent=None):
        """
        原实现接收一个三元组并按下标取值，调用方必须记住每个位置的含义。
        The original implementation took a three element tuple and indexed it,
        so every caller had to remember what each position meant.

        :param text: caption shown below the image, str
        :param image_file: image file to display, str
        :param item_size: size of the thumbnail, int/None
        :param parent: parent widget, QWidget/None
        """
        super(LabeledImage, self).__init__(parent)
        self.text = text
        self.image_file = image_file
        self.item_size = item_size or config.THUMBNAIL_SIZE

        self.label_image = QLabel(self)
        self.label_image.setAlignment(Qt.AlignCenter)
        self.label_text = QLabel(self)
        self.label_text.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)

        layout = QVBoxLayout()
        layout.addWidget(self.label_image)
        layout.addWidget(self.label_text)
        self.setLayout(layout)
        self.set_content()

    def set_content(self):
        """
        设置图片和标签内容。
        Set the image and the caption.

        :return None:
        """
        icon = QPixmap(self.image_file)
        icon = icon.scaled(self.item_size, self.item_size, Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
        self.label_image.setPixmap(icon)
        self.label_text.setText(self.text)
        # 名称过长时截断显示，完整名称通过提示气泡查看。
        # Long names are elided in place and shown in full as a tool tip.
        self.label_text.setToolTip(self.text)
