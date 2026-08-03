#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
命令行接口。
Command line interface.

原代码中有一个parse_args函数，但它既没有入口也没有被任何地方调用，而且默认的密钥
路径指向model/key_file.txt（实际位置是record/key_file.txt），因此从来无法使用。
The original code contained a ``parse_args`` function that had no entry point,
was never called and defaulted the key file to ``model/key_file.txt`` while the
real one lives in ``record/key_file.txt``, so it could never have worked.

用法示例 / Examples::

    python cli.py sort --input-dir ~/Pictures --date --place
    python cli.py check
    python cli.py list --category People
"""

import argparse
import logging
import sys

from core import config, db
from core import categories as registry
from core.categories import get_category
from core.logging_config import setup_logging
from core.queries import group_images
from sorting import IntegrityCheckPipeline, get_pipeline

logger = logging.getLogger(__name__)

IMPLEMENTED_CATEGORIES = [category.name for category in registry.CATEGORIES
                          if category.implemented]


def _progress_printer(category_name):
    """
    构造在终端上打印进度的回调。
    Build a callback printing the progress on the terminal.

    :param category_name: category name, str
    :return: progress callback, callable
    """
    state = {"last": -1}

    def report(percent):
        # 每提升10%才打印一次，避免刷屏。
        # Print only every 10% so the terminal is not flooded.
        if percent // 10 == state["last"] // 10 and percent != 100:
            return
        state["last"] = percent
        print("%-8s %3d%%" % (category_name, percent), file=sys.stderr)

    return report


def command_sort(args):
    """
    按选中的类别整理图片。
    Sort images by the selected categories.

    :param args: parsed arguments, argparse.Namespace
    :return: process exit code, int
    """
    selected = [name for name in IMPLEMENTED_CATEGORIES
                if getattr(args, name.lower())]
    if not selected:
        selected = list(IMPLEMENTED_CATEGORIES)

    exit_code = 0
    for category_name in selected:
        pipeline_class = get_pipeline(category_name)
        pipeline = pipeline_class(args.input_dir, args.output_dir,
                                  link_method=args.link_method)
        try:
            recorded = pipeline.run(progress=_progress_printer(category_name))
        except Exception as error:
            logger.error("Sorting by %s failed: %s", category_name, error)
            exit_code = 1
            continue
        print("%s: %d image(s) recorded." % (category_name, recorded))
    return exit_code


def command_check(args):
    """
    删除原始图片已经不存在的记录和链接。
    Remove the records and links of images that no longer exist.

    :param args: parsed arguments, argparse.Namespace
    :return: process exit code, int
    """
    removed = IntegrityCheckPipeline(args.output_dir).run(
        progress=_progress_printer("Check"))
    print("Removed %d stale record(s)." % removed)
    return 0


def command_list(args):
    """
    列出某一类别下的所有子类。
    List every subclass of a category.

    :param args: parsed arguments, argparse.Namespace
    :return: process exit code, int
    """
    category = get_category(args.category)
    with db.connection() as conn:
        groups = group_images(conn.cursor(), category)
    for _column, value, cover in groups:
        print("%-30s %s" % (value, cover))
    print("%d subclass(es) in %s." % (len(groups), category.name))
    return 0


def build_parser():
    """
    构造命令行解析器。
    Build the command line parser.

    :return: argument parser, argparse.ArgumentParser
    """
    parser = argparse.ArgumentParser(
        description="Sort personal photos by date, place, people and things.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="print debug messages")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.required = True

    sort_parser = subparsers.add_parser(
        "sort", help="import and sort a folder of images",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    sort_parser.add_argument("-i", "--input-dir", required=True,
                             help="folder holding the images to import")
    sort_parser.add_argument("-o", "--output-dir", default=str(config.OUTPUT_DIR),
                             help="folder receiving the image links")
    sort_parser.add_argument("--link-method", default=config.LINK_METHOD,
                             choices=("softlink", "hardlink", "copy", "move"),
                             help="how a sorted image is placed in the output")
    for category_name in IMPLEMENTED_CATEGORIES:
        sort_parser.add_argument("--%s" % category_name.lower(),
                                 action="store_true",
                                 help="sort by %s" % category_name.lower())
    sort_parser.set_defaults(handler=command_sort)

    check_parser = subparsers.add_parser(
        "check", help="remove records whose source image is gone",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    check_parser.add_argument("-o", "--output-dir", default=str(config.OUTPUT_DIR),
                              help="folder holding the image links")
    check_parser.set_defaults(handler=command_check)

    list_parser = subparsers.add_parser(
        "list", help="list the subclasses of a category",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    list_parser.add_argument("-c", "--category", required=True,
                             choices=[category.name for category in registry.CATEGORIES],
                             help="category to list")
    list_parser.set_defaults(handler=command_list)
    return parser


def main(argv=None):
    """
    命令行入口。
    Command line entry point.

    :param argv: command line arguments, list/None
    :return: process exit code, int
    """
    args = build_parser().parse_args(argv)
    setup_logging(args.verbose)
    config.ensure_directories()
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
