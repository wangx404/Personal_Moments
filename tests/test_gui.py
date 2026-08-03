#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
界面的回归测试。
Regression tests of the interface.

测试通过Qt的offscreen平台插件运行，因此不需要显示器。
The tests run through the offscreen Qt platform plugin and need no display.
"""

import json
import os

import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtWidgets import QApplication  # noqa: E402

from core import config, queries  # noqa: E402
from gui.session import SESSION  # noqa: E402
from sorting import DatePipeline  # noqa: E402

from .conftest import make_image  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    """
    整个测试会话共用一个QApplication。
    A single QApplication shared by the whole test session.

    :return: the application, QApplication
    """
    application = QApplication.instance() or QApplication([])
    return application


@pytest.fixture
def gui(data_dir, qapp):
    """
    打开指向临时数据库的界面会话。
    Open a GUI session pointing at the temporary database.

    :param data_dir: temporary data directory, pathlib.Path
    :param qapp: the application, QApplication
    :return: the session, Session
    """
    SESSION.open()
    yield SESSION
    SESSION.close()


@pytest.fixture
def populated(gui, photo_dir):
    """
    导入若干照片并补充人物和地点信息。
    Import a few photos and add person and place information.

    :param gui: the GUI session, Session
    :param photo_dir: directory holding the images, pathlib.Path
    :return: the imported image files, list
    """
    DatePipeline(str(photo_dir)).run()
    SESSION.refresh()
    cursor = SESSION.cursor
    images = sorted(queries.get_all_images_in_table(cursor, "Summary"))
    queries.update_image(cursor, "Summary", images[0], {
        "person": json.dumps(["Alice", "Bob"]),
        "image_name_person": json.dumps(["alice.jpg", "bob.jpg"]),
        "bbox": json.dumps([[0, 0, 1, 1], [2, 2, 3, 3]]),
        "feature": json.dumps([[0.1], [0.2]]),
        "province": "Beijing", "city": "Beijing", "district": "Haidian",
        "image_name_address": "a.jpg"})
    queries.update_image(cursor, "Summary", images[1], {
        "person": json.dumps(["Alice"]),
        "image_name_person": json.dumps(["alice2.jpg"]),
        "bbox": json.dumps([[0, 0, 1, 1]]),
        "feature": json.dumps([[0.1]])})
    SESSION.commit()
    return images


@pytest.fixture
def window(populated):
    """
    构造主窗口。
    Build the main window.

    :param populated: the imported images, list
    :return: the main window, MainWindow
    """
    from gui.main_window import MainWindow
    main_window = MainWindow()
    yield main_window
    main_window.close()


def open_page(window, name):
    """
    切换到指定页面。
    Switch to a page.

    :param window: the main window, MainWindow
    :param name: page name, str
    :return: the page, QWidget
    """
    button = getattr(window, "pushButton_%s" % name.lower())
    window.show_page(name, button)
    return window.pages[name][1]


class TestMainWindow(object):
    """
    主窗口由类别注册表生成页面。
    The main window builds its pages from the category registry.
    """

    def test_every_category_has_a_page(self, window):
        for name in ("Date", "Place", "People", "Thing", "Search", "Import",
                     "Setting", "About"):
            assert name in window.pages

    def test_switching_between_pages(self, window):
        for name in sorted(window.pages):
            page = open_page(window, name)
            assert window.workArea.currentWidget() is page

    def test_pressing_the_same_button_twice_keeps_the_page(self, window):
        page = open_page(window, "Date")
        assert open_page(window, "Date") is page
        assert window.workArea.currentWidget() is page

    def test_closing_releases_the_session(self, window):
        window.close()
        assert not SESSION.is_open


class TestCategoryPages(object):
    """
    分类页面的浏览与搜索。
    Browsing and searching on a category page.
    """

    def test_subclasses_are_listed(self, window):
        page = open_page(window, "People")
        names = [value for _column, value, _cover
                 in page.home.image_area.subclass_list]
        assert names == ["Alice", "Bob"]

    def test_opening_a_subclass(self, window):
        page = open_page(window, "People")
        page.home.image_area.tableWidget_image.setCurrentCell(0, 0)
        page.show_subclass()
        assert page.currentIndex() == 1
        assert page.subclass_view.subclass_name == "Alice"
        assert len(page.subclass_view.image_list) == 2

    def test_returning_to_the_index(self, window):
        page = open_page(window, "People")
        page.home.image_area.tableWidget_image.setCurrentCell(0, 0)
        page.show_subclass()
        page.subclass_view.pushButton_return.click()
        assert page.currentIndex() == 0

    def test_searching_by_date(self, window):
        page = open_page(window, "Date")
        page.home.pushButton_search.click()
        assert page.currentIndex() == 2
        assert len(page.search_view.image_list) == 3

    def test_a_search_without_results_stays_on_the_index(self, window, monkeypatch):
        page = open_page(window, "People")
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.warning",
                            lambda *args, **kwargs: None)
        page.home.lineEdit_p1.setText("Nobody At All")
        page.home.pushButton_search.click()
        assert page.currentIndex() == 0

    def test_searching_people_without_a_name(self, window, monkeypatch):
        page = open_page(window, "People")
        warnings = []
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.warning",
                            lambda parent, title, text, *args: warnings.append(text))
        page.home.lineEdit_p1.setText("")
        page.home.pushButton_search.click()
        assert warnings and "name" in warnings[0]
        assert page.currentIndex() == 0

    def test_the_thing_page_reads_its_own_field(self, window):
        # 原代码读取的是lineEdit_people，而该页面上根本没有这个控件。
        # The original read lineEdit_people, a widget this page does not have.
        page = open_page(window, "Thing")
        page.home.lineEdit_thing.setText("cat")
        assert page.home.search() == []

    def test_place_combo_boxes_cascade(self, window):
        page = open_page(window, "Place")
        home = page.home
        home.comboBox_province.setCurrentIndex(
            home.comboBox_province.findText("Beijing"))
        home.query_city()
        cities = [home.comboBox_city.itemText(index)
                  for index in range(home.comboBox_city.count())]
        assert cities == ["None", "Beijing"]
        home.comboBox_city.setCurrentIndex(home.comboBox_city.findText("Beijing"))
        home.query_district()
        districts = [home.comboBox_district.itemText(index)
                     for index in range(home.comboBox_district.count())]
        assert districts == ["None", "Haidian"]

    def test_changing_the_province_clears_the_districts(self, window):
        page = open_page(window, "Place")
        home = page.home
        home.comboBox_province.setCurrentIndex(
            home.comboBox_province.findText("Beijing"))
        home.query_city()
        home.comboBox_city.setCurrentIndex(home.comboBox_city.findText("Beijing"))
        home.query_district()
        assert home.comboBox_district.count() == 2
        home.comboBox_province.setCurrentIndex(
            home.comboBox_province.findText("None"))
        home.query_city()
        # 原代码只刷新城市，旧的城区会留在下拉框里。
        # The original only refreshed the cities and left stale districts.
        assert home.comboBox_district.count() == 1


class TestDeleteFromSubclass(object):
    """
    从子类中移除图片。
    Removing an image from a subclass.
    """

    def test_removing_one_image(self, window):
        page = open_page(window, "People")
        page.home.image_area.tableWidget_image.setCurrentCell(0, 0)
        page.show_subclass()
        view = page.subclass_view
        assert len(view.image_list) == 2

        view.delete_images([0])
        assert len(view.image_list) == 1
        SESSION.refresh()
        assert len(queries.people_search(SESSION.cursor, "Alice", "AND", None)) == 1

    def test_the_counter_stays_in_step_with_the_list(self, window):
        page = open_page(window, "People")
        page.home.image_area.tableWidget_image.setCurrentCell(0, 0)
        page.show_subclass()
        view = page.subclass_view
        view.delete_images([0])
        # 原代码按选中格子数递减计数，计数与列表长度会失去同步。
        # The original decremented a separate counter by the number of selected
        # cells, which drifted away from the length of the list.
        assert view.item_count() == len(view.image_list)

    def test_selecting_an_empty_cell_selects_nothing(self, window):
        page = open_page(window, "People")
        page.home.image_area.tableWidget_image.setCurrentCell(0, 0)
        page.show_subclass()
        view = page.subclass_view
        view.tableWidget_image.setCurrentCell(view.row_num - 1,
                                              view.column_num - 1)
        assert view.selected_indexes() == []


class TestRenameSubclass(object):
    """
    子类的重命名。
    Renaming a subclass.
    """

    def test_renaming_updates_the_list_and_the_database(self, window, monkeypatch):
        page = open_page(window, "People")
        area = page.home.image_area
        monkeypatch.setattr("PyQt5.QtWidgets.QInputDialog.getText",
                            lambda *args, **kwargs: ("Robert", True))
        index = [position for position, (_column, value, _cover)
                 in enumerate(area.subclass_list) if value == "Bob"][0]
        area.rename_selected(index, 0, index)

        # 原代码把整个元组写回了列表，破坏了后续的所有查询。
        # The original wrote whole tuples back into the list and corrupted every
        # later query.
        assert area.subclass_list[index] == ("person", "Robert",
                                             area.subclass_list[index][2])
        SESSION.refresh()
        assert queries.people_search(SESSION.cursor, "Robert", "AND", None)

    def test_a_duplicate_name_is_rejected(self, window, monkeypatch):
        page = open_page(window, "People")
        area = page.home.image_area
        warnings = []
        monkeypatch.setattr("PyQt5.QtWidgets.QInputDialog.getText",
                            lambda *args, **kwargs: ("Alice", True))
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.warning",
                            lambda parent, title, text, *args: warnings.append(text))
        index = [position for position, (_column, value, _cover)
                 in enumerate(area.subclass_list) if value == "Bob"][0]
        area.rename_selected(index, 0, index)
        assert warnings == ["Same name already exists"]
        assert area.subclass_list[index][1] == "Bob"

    def test_cancelling_changes_nothing(self, window, monkeypatch):
        page = open_page(window, "People")
        area = page.home.image_area
        monkeypatch.setattr("PyQt5.QtWidgets.QInputDialog.getText",
                            lambda *args, **kwargs: ("", False))
        before = list(area.subclass_list)
        area.rename_selected(0, 0, 0)
        assert area.subclass_list == before

    def test_renaming_moves_the_directory(self, window, monkeypatch):
        (config.OUTPUT_DIR / "People" / "Bob").mkdir(parents=True)
        page = open_page(window, "People")
        area = page.home.image_area
        monkeypatch.setattr("PyQt5.QtWidgets.QInputDialog.getText",
                            lambda *args, **kwargs: ("Robert", True))
        index = [position for position, (_column, value, _cover)
                 in enumerate(area.subclass_list) if value == "Bob"][0]
        area.rename_selected(index, 0, index)
        assert (config.OUTPUT_DIR / "People" / "Robert").is_dir()


class TestPagination(object):
    """
    分页逻辑现在由一个混入类统一实现。
    The paging logic is now implemented once, by a mixin.
    """

    @pytest.fixture
    def view(self, window):
        page = open_page(window, "Date")
        page.home.pushButton_search.click()
        view = page.search_view
        view.set_images(["/photos/%d.jpg" % number for number in range(45)],
                        "Many")
        return view

    def test_page_count(self, view):
        assert view.page_size == 20
        assert view.last_page == 2

    def test_walking_through_the_pages(self, view):
        view.show_next_page()
        assert view.current_page == 1
        view.show_last_page()
        assert view.current_page == 2
        view.show_previous_page()
        assert view.current_page == 1
        view.show_first_page()
        assert view.current_page == 0

    def test_going_past_the_end(self, view, monkeypatch):
        notices = []
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.information",
                            lambda parent, title, text, *args: notices.append(text))
        view.show_last_page()
        view.show_next_page()
        assert view.current_page == 2
        assert notices

    def test_index_arithmetic(self, view):
        view.show_next_page()
        assert view.grid_index(0, 0) == 20
        assert view.grid_index(1, 2) == 26

    def test_out_of_range_cells_are_invalid(self, view):
        view.set_images(["/photos/a.jpg"], "One")
        assert view.index_is_valid(0)
        assert not view.index_is_valid(1)

    def test_an_empty_result_reports_failure(self, view):
        assert view.set_images([], "None at all") is False


class TestImageViewer(object):
    """
    图片查看器的缩放。
    Zooming in the image viewer.
    """

    @pytest.fixture
    def viewer(self, gui, tmp_path):
        from gui.widgets import ImageViewer
        image = make_image(tmp_path / "big.jpg", size=(64, 48))
        return ImageViewer(image)

    def test_zoom_in_respects_the_upper_bound(self, viewer):
        # 原代码用缩小步长判断放大上限，因此上限永远不会生效。
        # The original tested the upper bound with the zoom out step, so the
        # limit never applied.
        viewer.scale_factor = viewer.maximum_factor
        before = viewer.scale_factor
        viewer.zoom_in()
        assert viewer.scale_factor == before

    def test_zoom_out_respects_the_lower_bound(self, viewer):
        viewer.scale_factor = viewer.minimum_factor
        before = viewer.scale_factor
        viewer.zoom_out()
        assert viewer.scale_factor == before

    def test_zooming_in_and_out(self, viewer):
        viewer.scale_factor = 1.0
        viewer.zoom_in()
        assert viewer.scale_factor > 1.0

    def test_the_scroll_area_is_in_the_layout(self, viewer):
        # 原代码调用addChildWidget，滚动区域从未真正加入布局。
        # The original called addChildWidget and the scroll area never actually
        # joined the layout.
        assert viewer.centerLayout.indexOf(viewer.scrollArea) >= 0

    def test_a_broken_image_does_not_crash(self, viewer, tmp_path):
        broken = tmp_path / "broken.jpg"
        broken.write_text("not an image", encoding="utf-8")
        viewer.image_file = str(broken)
        viewer.display()


class TestImportPage(object):
    """
    导入页面。
    The import page.
    """

    def test_processing_without_a_folder_warns(self, window, monkeypatch):
        page = open_page(window, "Import")
        warnings = []
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.warning",
                            lambda parent, title, text, *args: warnings.append(text))
        page.pushButton_process.click()
        # 原代码会启动四个线程，它们随后各自因input_dir为None而崩溃。
        # The original started four threads that each crashed on an input
        # directory of None.
        assert warnings and "folder" in warnings[0]
        assert not page.worker.isRunning()

    def test_a_progress_bar_exists_for_every_category(self, window):
        page = open_page(window, "Import")
        assert set(page.progress_bars) == {"Date", "Place", "People", "Thing"}

    def test_progress_updates_the_matching_bar(self, window):
        page = open_page(window, "Import")
        page.set_progress("Date", 42)
        assert page.progressBar_date.value() == 42

    def test_progress_of_an_unknown_category_is_ignored(self, window):
        page = open_page(window, "Import")
        page.set_progress("Nonexistent", 42)


class TestSettingPage(object):
    """
    密钥设置页面。
    The key setting page.
    """

    def test_saved_keys_are_shown_again(self, gui, qapp):
        from gui.pages import SettingPage
        config.KEY_FILE.write_text("api_key:KEY\nsecret_key:SECRET\n",
                                   encoding="utf-8")
        page = SettingPage()
        assert page.lineEdit_key.text() == "KEY"
        assert page.lineEdit_sk.text() == "SECRET"

    def test_saving_requires_both_fields(self, gui, qapp, monkeypatch):
        from gui.pages import SettingPage
        page = SettingPage()
        warnings = []
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.warning",
                            lambda parent, title, text, *args: warnings.append(text))
        page.lineEdit_key.setText("only the key")
        page.lineEdit_sk.setText("")
        page.set_api_key()
        assert warnings
        assert not os.path.exists(str(config.KEY_FILE))

    def test_saving_both_fields(self, gui, qapp, monkeypatch):
        from gui.pages import SettingPage
        page = SettingPage()
        monkeypatch.setattr("PyQt5.QtWidgets.QMessageBox.information",
                            lambda *args, **kwargs: None)
        page.lineEdit_key.setText("KEY")
        page.lineEdit_sk.setText("SECRET")
        page.set_api_key()
        from utils.common_utils import load_api_key
        assert load_api_key(config.KEY_FILE)["api_key"] == "KEY"


class TestRefreshAfterImport(object):
    """
    导入完成后界面应该能看到新照片。
    Newly imported photos have to become visible in the interface.
    """

    def test_reloading_picks_up_new_records(self, window, photo_dir, tmp_path):
        page = open_page(window, "Date")
        before = len(page.home.image_area.subclass_list)

        extra = tmp_path / "more"
        make_image(extra / "later.jpg")
        os.utime(str(extra / "later.jpg"), (0, 0))
        DatePipeline(str(extra)).run()

        window.reload_pages()
        # 原实现只在构造时查询一次，必须重启应用才能看到新照片。
        # The original queried only at construction time and needed a restart.
        assert len(page.home.image_area.subclass_list) == before + 1
