#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Created on Fri Jun 28 14:34:43 2019
@author: wangxin

个人时光：应用入口。
Personal Moments: application entry point.

界面代码位于gui包中，后端位于core、utils和sorting包中。
The interface lives in the ``gui`` package and the backend in the ``core``,
``utils`` and ``sorting`` packages.
"""

import sys

from gui.app import main

if __name__ == "__main__":
    sys.exit(main())
