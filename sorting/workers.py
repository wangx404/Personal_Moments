#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
把整理流程包装成Qt线程。
Wrapping the sorting pipelines into Qt threads.

原代码为四个流程分别写了一个QThread子类，并且在点击"处理"时同时启动它们：四个线程
会各自遍历同一个目录、各自打开同一个SQLite文件，很容易互相锁死。这里改为一个线程按
顺序执行选中的流程。
The original code had one QThread subclass per pipeline and started all four at
once when "process" was clicked. The four threads each traversed the same
directory and opened the same SQLite file, which easily deadlocked them. A
single thread now runs the selected pipelines one after another.
"""

import logging

from PyQt5.QtCore import QThread, pyqtSignal

from .pipelines import IntegrityCheckPipeline, get_pipeline

logger = logging.getLogger(__name__)


class _StoppableWorker(QThread):
    """
    支持中途停止的工作线程。
    A worker thread that can be asked to stop.
    """

    # 任务名称与进度百分比。
    # Task name and progress percentage.
    progress = pyqtSignal(str, int)
    # 任务名称与错误信息。
    # Task name and error message.
    failed = pyqtSignal(str, str)

    def __init__(self, parent=None):
        """
        :param parent: parent object, QObject/None
        """
        super(_StoppableWorker, self).__init__(parent)
        self._stop_requested = False

    def stop(self):
        """
        请求线程在处理完当前图片后停止。
        Ask the thread to stop after the image it is working on.

        :return None:
        """
        self._stop_requested = True

    def should_stop(self):
        """
        判断是否已经收到停止请求。
        Tell whether a stop has been requested.

        :return: whether to stop, bool
        """
        return self._stop_requested

    def _progress_callback(self, task_name):
        """
        构造上报进度的回调。
        Build the callback that reports progress for one task.

        :param task_name: task name, str
        :return: progress callback, callable
        """
        def report(percent):
            self.progress.emit(task_name, percent)
        return report


class ImportWorker(_StoppableWorker):
    """
    依次执行选中类别的整理流程。
    Run the pipelines of the selected categories one after another.
    """

    def __init__(self, parent=None):
        """
        :param parent: parent object, QObject/None
        """
        super(ImportWorker, self).__init__(parent)
        self.input_dir = None
        self.output_dir = None
        self.category_names = []

    def run(self):
        """
        执行所有选中的流程，单个流程的失败不会影响其他流程。
        Run every selected pipeline; a failing one does not stop the others.

        :return None:
        """
        self._stop_requested = False
        for category_name in self.category_names:
            if self.should_stop():
                break
            try:
                pipeline = get_pipeline(category_name)(self.input_dir,
                                                       self.output_dir)
                pipeline.run(progress=self._progress_callback(category_name),
                             should_stop=self.should_stop)
            except Exception as error:
                logger.exception("Sorting by %s failed", category_name)
                self.failed.emit(category_name, str(error))


class CheckWorker(_StoppableWorker):
    """
    执行失效记录检查。
    Run the stale record check.
    """

    TASK_NAME = "Check"

    def __init__(self, parent=None):
        """
        :param parent: parent object, QObject/None
        """
        super(CheckWorker, self).__init__(parent)
        self.output_dir = None

    def run(self):
        """
        检查数据库中记录的原始图片是否仍然存在。
        Check that the source images recorded in the database still exist.

        :return None:
        """
        self._stop_requested = False
        try:
            pipeline = IntegrityCheckPipeline(self.output_dir)
            pipeline.run(progress=self._progress_callback(self.TASK_NAME),
                         should_stop=self.should_stop)
        except Exception as error:
            logger.exception("Integrity check failed")
            self.failed.emit(self.TASK_NAME, str(error))
