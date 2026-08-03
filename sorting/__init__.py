#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
图片整理流程。
Image sorting pipelines.

``pipelines``中的流程不依赖PyQt5，因此命令行和测试可以直接使用；``workers``则是
把流程包装成Qt线程，供界面使用。
The pipelines in ``pipelines`` do not depend on PyQt5, so the command line and
the tests can use them directly; ``workers`` wraps them into a Qt thread for
the GUI.
"""

from .pipelines import (PIPELINES, DatePipeline, IntegrityCheckPipeline,
                        PeoplePipeline, PlacePipeline, SortPipeline,
                        ThingPipeline, TransientError, get_pipeline)

__all__ = ["PIPELINES", "DatePipeline", "IntegrityCheckPipeline",
           "PeoplePipeline", "PlacePipeline", "SortPipeline", "ThingPipeline",
           "TransientError", "get_pipeline"]
