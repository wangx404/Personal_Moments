#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
主窗口工作区中的各个页面。
The pages shown in the working area of the main window.
"""

from .about_page import AboutPage
from .category import CATEGORY_PAGES, CategoryStack, build_category_page
from .import_page import ImportPage
from .search_page import SearchPage
from .setting_page import SettingPage
from .welcome_page import WelcomePage

__all__ = ["AboutPage", "CATEGORY_PAGES", "CategoryStack", "ImportPage",
           "SearchPage", "SettingPage", "WelcomePage", "build_category_page"]
