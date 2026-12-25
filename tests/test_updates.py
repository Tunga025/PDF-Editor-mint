"""New versions: what is accepted, and what the person sees."""
import hashlib
import json

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from pdfthai import updater as ui_updater
from pdfthai import updates
from pdfthai.system import SYSTEM
from test_ui import qt, win  # noqa: F401

FILE = b"the new program" * 9000


def announced(**change):
    told = {"version": "9.0.0", "url": SYSTEM.update_home + "/raw/download/new.exe",
            "sha256": hashlib.sha256(FILE).hexdigest(), "size": len(FILE)}
    return {**told, **change}


@pytest.fixture
def server(monkeypatch):
    """Answers downloads from memory. Change its entries to change the answers."""
    files = {SYSTEM.update_manifest: json.dumps(announced()).encode(), announced()["url"]: FILE}

    def download(url, path, progress):
        data = files[url]
        if isinstance(data, Exception):
            raise data
        with open(path, "wb") as out:
            for start in range(0, len(data), 1000):
                out.write(data[start:start + 1000])
                if not progress(min(start + 1000, len(data)), len(data)):
                    return False
        return True
    monkeypatch.setattr(SYSTEM, "download", download)
    return files


@pytest.mark.parametrize("change", (
    {"url": "https://example.com/new.exe"}, {"url": "http://github.com/Tunga025/PDF-Editor-mint/raw/new.exe"},
    {"url": SYSTEM.update_home + "-other/raw/new.exe"}, {"url": SYSTEM.update_home + "/../else/new.exe"},
    {"sha256": "12"}, {"size": 0}, {"size": 10 ** 12}, {"size": "x"}, {"version": "new"}, {"version": "1.2; rm"}))
def test_bad_announcements_are_refused(change):
    with pytest.raises(updates.UpdateError):
        updates.read_release(json.dumps(announced(**change)))


@pytest.mark.parametrize("text", ("", "[]", "{}", "<html>", "null"))
def test_nonsense_is_refused(text):
    with pytest.raises(updates.UpdateError):
        updates.read_release(text)


@pytest.mark.parametrize("version, newer", (("1.2.10", True), ("99.0", True), ("1.2.4", False), (updates.VERSION, False), ("1.0.9", False)))
def test_versions_are_compared_as_numbers(version, newer):
    assert updates.read_release(json.dumps(announced(version=version))).is_newer == newer


def test_fetch_checks_the_file(server):
    release = updates.latest_release()
    assert updates.fetch(release, lambda *_: True).read_bytes() == FILE
    server[release.url] = FILE[:-1] + b"!"
    with pytest.raises(updates.UpdateError):
        updates.fetch(release, lambda *_: True)
    server[release.url] = FILE + b"more"
    with pytest.raises(updates.UpdateError):
        updates.fetch(release, lambda *_: True)
    server[release.url] = FILE
    assert updates.fetch(release, lambda *_: False) is None


@pytest.fixture
def told(monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: said.append(a[2]))
    monkeypatch.setattr(ui_updater, "show_error", lambda _w, title, _e: said.append(title))
    return said


def wait(condition):
    for _ in range(200):
        if condition():
            return
        QTest.qWait(20)
    raise AssertionError("nothing happened")


@pytest.fixture
def installed(monkeypatch):
    done = []
    monkeypatch.setattr(SYSTEM, "update_obstacle", lambda: None)
    monkeypatch.setattr(SYSTEM, "install_update", lambda path: done.append(path.read_bytes()) or True)
    return done


def test_offer_and_install(win, server, told, installed):  # noqa: F811
    bar = win.updater._bar
    win.updater.look()
    wait(bar.isVisible)
    bar.update_button.click()
    assert installed == [FILE] and not win.isVisible() and not told


def test_later(win, server):  # noqa: F811
    win.updater.look()
    wait(win.updater._bar.isVisible)
    win.updater._bar.later.click()
    assert not win.updater._bar.isVisible()


def test_offer_stays_when_the_language_changes(win, server, qt):  # noqa: F811
    win.updater.look()
    wait(win.updater._bar.isVisible)
    win.change_language("en")
    QTest.qWait(50)
    assert win.updater._bar.isVisible() and win.updater._bar.update_button.text() == "Update"
    win.change_language("th")
    QTest.qWait(50)


def test_unsaved_work_can_stop_it(win, server, told, installed, monkeypatch):  # noqa: F811
    win.updater.look()
    wait(win.updater._bar.isVisible)
    monkeypatch.setattr(win, "_leave", lambda: False)
    win.updater._bar.update_button.click()
    assert not installed and win.isVisible() and win.updater._bar.isVisible()
    monkeypatch.undo()


def test_damaged_download_changes_nothing(win, server, told, installed):  # noqa: F811
    win.updater.look()
    wait(win.updater._bar.isVisible)
    server[announced()["url"]] = b"x" * len(FILE)
    win.updater._bar.update_button.click()
    assert not installed and win.isVisible() and told == ["อัปเดตไม่สำเร็จ โปรแกรมที่ใช้อยู่ไม่เปลี่ยน"]


def test_silent_without_a_network(win, server, told):  # noqa: F811
    server[SYSTEM.update_manifest] = OSError("no network")
    win.updater.look()
    wait(lambda: not win.updater._busy)
    assert not told and not win.updater._bar.isVisible()
    win.updater.look_now()
    wait(lambda: told)


def test_asked_when_up_to_date(win, server, told):  # noqa: F811
    server[SYSTEM.update_manifest] = json.dumps(announced(version=updates.VERSION)).encode()
    win.updater.look_now()
    wait(lambda: told)
    assert told == ["ใช้เวอร์ชันล่าสุดอยู่แล้ว"]


def test_a_copy_that_cannot_replace_itself_opens_the_page(win, server, told, monkeypatch):  # noqa: F811
    opened = []
    monkeypatch.setattr(ui_updater.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    win.updater.look()
    wait(win.updater._bar.isVisible)
    win.updater._bar.update_button.click()
    assert opened == [SYSTEM.update_page] and told and win.isVisible()
