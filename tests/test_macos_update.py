"""The swap of the Mac app, run for real with made-up apps; the macOS tools are stood in for."""
import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

from pdfthai.system import macos_update
from pdfthai.system.macos_update import (MacUpdate, UpdateError, _announced_size, download, installed_app,
                                          obstacle, take_new_name)


def make_app(path, version, identifier="com.pdfthai.editor"):
    (path / "Contents" / "MacOS").mkdir(parents=True)
    info = {"CFBundleIdentifier": identifier, "CFBundleShortVersionString": version}
    (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    return path


def version_of(app):
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"]


@pytest.fixture
def place(tmp_path, monkeypatch):
    """An installed 1.0, a "disk image" that is a folder with 2.0, and an opener that notes what it opened."""
    app = make_app(tmp_path / "Applications" / "PDF Editor Mint.app", "1.0")
    image = tmp_path / "new.dmg"
    make_app(image / "PDF Editor Mint.app", "2.0")
    opener = tmp_path / "opener"
    opener.write_text(f'#!/bin/sh\necho "$1" >> "{tmp_path}/opened"\n')
    opener.chmod(0o755)

    def run(command, **options):
        tool = Path(command[0]).name
        if tool == "hdiutil" and command[1] == "attach":
            shutil.copytree(command[2], command[-1], dirs_exist_ok=True)
        elif tool == "hdiutil":
            shutil.rmtree(command[2])
            Path(command[2]).mkdir()
        elif tool == "ditto":
            shutil.copytree(command[1], command[2])
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(macos_update.subprocess, "run", run)
    return app, image, opener


def swap(update, opener):
    gone = subprocess.Popen(["true"])
    gone.wait()
    return update.swap_after_quit(gone.pid, opener).wait(20)


def test_new_app_takes_the_place_of_the_old_one(place, tmp_path):
    app, image, opener = place
    update = MacUpdate(app, image)
    update.prepare()
    assert version_of(app) == "1.0"  # nothing changes while the program still runs
    assert swap(update, opener) == 0
    assert version_of(app) == "2.0" and [p.name for p in app.parent.iterdir()] == [app.name]
    assert (tmp_path / "opened").read_text().splitlines() == [str(app)]


def test_nothing_happens_when_the_person_stays(place, tmp_path):
    app, image, opener = place
    update = MacUpdate(app, image)
    update.prepare()
    update.cancel()
    assert swap(update, opener) == 0
    assert version_of(app) == "1.0" and not (tmp_path / "opened").exists()


def test_old_app_comes_back_when_the_new_one_does_not_open(place, tmp_path):
    app, image, opener = place
    opener.write_text(f'#!/bin/sh\ngrep -q ">2.0<" "$1/Contents/Info.plist" 2>/dev/null && exit 1\necho "$1" >> "{tmp_path}/opened"\n')
    update = MacUpdate(app, image)
    update.prepare()
    assert swap(update, opener) == 1
    assert version_of(app) == "1.0" and [p.name for p in app.parent.iterdir()] == [app.name]
    assert (tmp_path / "opened").read_text().splitlines() == [str(app), str(image)]


@pytest.mark.parametrize("version, identifier", [("0.9", "com.pdfthai.editor"), ("1.0", "com.pdfthai.editor"), ("2.0", "com.someone.else")])
def test_wrong_program_or_version_is_refused(place, version, identifier):
    app, image, _ = place
    shutil.rmtree(image)
    make_app(image / "PDF Editor Mint.app", version, identifier)
    with pytest.raises(UpdateError):
        MacUpdate(app, image).prepare()
    assert [p.name for p in app.parent.iterdir()] == [app.name]


def test_image_without_an_app_is_refused(place):
    app, image, _ = place
    shutil.rmtree(image)
    image.mkdir()
    with pytest.raises(UpdateError):
        MacUpdate(app, image).prepare()


def test_where_the_app_runs_from():
    app = installed_app("/Applications/PDF Editor Mint.app/Contents/MacOS/PDFThai")
    assert app == Path("/Applications/PDF Editor Mint.app")
    assert installed_app("/usr/bin/python3") is None


def test_places_that_cannot_be_updated(tmp_path):
    assert obstacle(None)
    assert obstacle(Path("/Volumes/PDF Editor Mint/PDF Editor Mint.app"))
    assert obstacle(Path("/private/var/folders/x/AppTranslocation/1/d/PDF Editor Mint.app"))
    assert obstacle(tmp_path / "missing" / "PDF Editor Mint.app")
    assert obstacle(make_app(tmp_path / "PDF Editor Mint.app", "1.0")) is None


def test_script_gives_up_while_the_program_stays_open(place, tmp_path):
    app, image, opener = place
    update = MacUpdate(app, image)
    update.prepare()
    with subprocess.Popen(["sleep", "30"]) as stays:
        assert update.swap_after_quit(stays.pid, opener, seconds=1).wait(20) == 0
        stays.kill()
    assert version_of(app) == "1.0" and [p.name for p in app.parent.iterdir()] == [app.name]
    assert not (tmp_path / "opened").exists()


def test_size_of_a_download_is_the_last_one_named(tmp_path):
    headers = tmp_path / "headers"
    assert _announced_size(headers) == 0
    headers.write_text("HTTP/2 302\r\ncontent-length: 0\r\n\r\nHTTP/2 200\r\nContent-Length: 90988241\r\n\r\n")
    assert _announced_size(headers) == 90988241


def test_download_only_takes_https_and_can_be_stopped(tmp_path):
    assert not download("http://example.com/x", tmp_path / "x", lambda done, total: True)
    assert not download("file:///etc/hostname", tmp_path / "x", lambda done, total: True)


def gone_process():
    gone = subprocess.Popen(["true"])
    gone.wait()
    return gone.pid


def test_an_updated_app_takes_the_new_name_after_it_quits(tmp_path):
    app = make_app(tmp_path / "PDF Editor Mint.app", "2.0")
    assert take_new_name(app, "M&T Craft PDF", gone_process()).wait(20) == 0
    assert version_of(tmp_path / "M&T Craft PDF.app") == "2.0"
    assert not app.exists()


def test_the_name_stays_when_another_app_has_the_new_one(tmp_path):
    app = make_app(tmp_path / "PDF Editor Mint.app", "2.0")
    other = make_app(tmp_path / "M&T Craft PDF.app", "3.0")
    take_new_name(app, "M&T Craft PDF", gone_process()).wait(20)
    assert (version_of(app), version_of(other)) == ("2.0", "3.0")
    assert [path.name for path in other.iterdir()] == ["Contents"]


def test_nothing_is_renamed_without_need_or_during_an_update(tmp_path):
    app = make_app(tmp_path / "PDF Editor Mint.app", "2.0")
    assert take_new_name(None, "M&T Craft PDF") is None
    assert take_new_name(app, "PDF Editor Mint") is None
    make_app(tmp_path / ".PDF Editor Mint-new.app", "3.0")
    assert take_new_name(app, "M&T Craft PDF") is None
