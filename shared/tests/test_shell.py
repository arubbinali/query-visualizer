"""The parts of the window and of the way between page and Python that need no screen."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shell import App, Refused  # noqa: E402
from shell.assemble import assemble  # noqa: E402
from shell.store import Store, write  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("ENHANCED_DATA", str(tmp_path / "data"))
    return App("Test", str(tmp_path / "app.py"))


def ask(app, name, number=1, **given):
    """Calls a function the way the page does and waits for the answer."""
    there, answer = threading.Event(), []
    app.dispatch({"id": number, "do": name, "with": given}, lambda message: (answer.append(message), there.set()))
    assert there.wait(5)
    return answer[0]


def test_an_answer(app):
    app.call("add")(lambda a, b: a + b)
    assert ask(app, "add", 7, a=2, b=3) == {"id": 7, "ok": 5}


def test_what_goes_wrong_is_said_plainly(app):
    @app.call("no")
    def no():
        raise Refused("There is no table called pupils.", place=[3, 9])

    assert ask(app, "no") == {"id": 1, "error": {"message": "There is no table called pupils.", "place": [3, 9]}}
    assert "no function called" in ask(app, "nothing")["error"]["message"]


def test_a_mistake_in_the_app_never_writes_down_what_was_typed(app):
    @app.call("broken")
    def broken(password):
        raise ZeroDivisionError("division by zero")

    answer = ask(app, "broken", password="do not keep me")
    assert answer["error"]["original"] == "ZeroDivisionError: division by zero"
    for one in app.log.handlers:
        one.flush()
    kept = (app.data / "log.txt").read_text("utf-8")
    assert "ZeroDivisionError" in kept and "do not keep me" not in kept


def test_work_can_be_stopped(app):
    begun, ended = threading.Event(), []

    @app.call("long")
    def long(job):
        job.on_stop(lambda: ended.append("told"))
        begun.set()
        while True:
            job.check()
            time.sleep(0.002)

    answers, there = [], threading.Event()
    app.dispatch({"id": 4, "do": "long"}, lambda message: (answers.append(message), there.set()))
    assert begun.wait(5)
    app.dispatch({"stop": 4}, None)
    assert there.wait(5)
    assert answers == [{"id": 4, "stopped": True}] and ended == ["told"] and not app.jobs


def test_an_error_after_stopping_is_only_a_stop(app):
    begun = threading.Event()

    @app.call("cut")
    def cut(job):
        begun.set()
        job.stopped.wait(5)
        raise OSError("the line was cut")

    answers, there = [], threading.Event()
    app.dispatch({"id": 5, "do": "cut"}, lambda message: (answers.append(message), there.set()))
    assert begun.wait(5)
    app.dispatch({"stop": 5}, None)
    assert there.wait(5) and answers == [{"id": 5, "stopped": True}]


def test_one_lane_is_one_after_another(app):
    seen, now = [], []

    @app.call("step", lane="work")
    def step(n):
        now.append(n)
        assert len(now) == 1
        time.sleep(0.004)
        seen.append(now.pop())

    done = [threading.Event() for _ in range(12)]
    for n, one in enumerate(done):
        app.dispatch({"id": n, "do": "step", "with": {"n": n}}, lambda _, one=one: one.set())
    assert all(one.wait(5) for one in done) and seen == list(range(12))


def test_progress_reaches_the_page(app):
    heard = []
    app.ears.append(heard.append)

    @app.call("count")
    def count(job):
        job.tell(done=1, of=2)

    ask(app, "count", 9)
    assert heard == [{"event": "progress", "data": {"call": 9, "done": 1, "of": 2}}]


def test_a_file_is_the_old_or_the_new_one(tmp_path):
    file = tmp_path / "deep" / "note.txt"
    write(file, "first")
    write(file, b"second")
    assert file.read_text("utf-8") == "second" and [one.name for one in file.parent.iterdir()] == ["note.txt"]

    class Broken:
        def encode(self, _):
            raise RuntimeError

    with pytest.raises(RuntimeError):
        write(file, Broken())
    assert file.read_text("utf-8") == "second" and len(list(file.parent.iterdir())) == 1


def test_what_is_remembered(tmp_path):
    file = tmp_path / "settings.json"
    one = Store(file, {"theme": "dark"})
    assert one.get("theme") == "dark" and not file.exists()
    one.put(theme="light", window={"zoomed": True})
    assert Store(file, {"theme": "dark"}).all() == {"theme": "light", "window": {"zoomed": True}}
    file.write_text("{ half of", "utf-8")
    assert Store(file, {"theme": "dark"}).get("theme") == "dark"
    file.write_text("[1, 2]", "utf-8")
    assert Store(file, {"theme": "dark"}).all() == {"theme": "dark"}


def test_no_dialog_without_a_window(app, monkeypatch):
    monkeypatch.delenv("ENHANCED_DIALOG", raising=False)
    assert app.save("Save", "list.csv", [("CSV", "*.csv")], lambda: "a,b") is None
    assert app.ask_open("Open", [("Text", "*.txt")]) is None


def test_a_file_that_cannot_be_read_is_never_lost(tmp_path):
    file = tmp_path / "notes.json"
    file.write_text('{"notes": ["half of', "utf-8")
    one = Store(file, {"notes": []})
    assert one.get("notes") == [] and not file.exists()
    one.put(notes=["new"])
    kept = [each for each in tmp_path.iterdir() if ".broken" in each.name]
    assert [each.read_text("utf-8") for each in kept] == ['{"notes": ["half of']
    assert Store(file).get("notes") == ["new"]


def test_a_file_that_cannot_be_opened_stays_as_it_is(tmp_path):
    held = tmp_path / "held.json"
    held.mkdir()  # opening this one is refused, like a file that another program holds
    (held / "inside").write_text("still here", "utf-8")
    one = Store(held, {"theme": "dark"})
    one.put(theme="light")
    assert one.get("theme") == "light" and (held / "inside").read_text("utf-8") == "still here"
    assert [each.name for each in tmp_path.iterdir()] == ["held.json"]


def test_saving_a_file(app, tmp_path, monkeypatch):
    monkeypatch.setenv("ENHANCED_DIALOG", str(tmp_path / "list.csv"))
    assert app.save("Save", "list.csv", [("CSV", "*.csv")], lambda: "a,b") == str(tmp_path / "list.csv")
    assert (tmp_path / "list.csv").read_text("utf-8") == "a,b"
    monkeypatch.setenv("ENHANCED_DIALOG", "")
    assert app.save("Save", "list.csv", [("CSV", "*.csv")], "never written") is None
    (tmp_path / "folder").mkdir()
    monkeypatch.setenv("ENHANCED_DIALOG", str(tmp_path / "folder"))
    with pytest.raises(Refused, match="could not be saved"):
        app.save("Save", "list.csv", [("CSV", "*.csv")], "x")


def test_the_page_is_put_together(tmp_path):
    shared, own = tmp_path / "shared" / "ui", tmp_path / "app" / "ui"
    write(shared / "js" / "dom.js", "shared")
    write(own / "index.html", "one")
    out = assemble(tmp_path / "app", tmp_path / "shared")
    names = lambda: sorted(str(one.relative_to(out)).replace("\\", "/") for one in out.rglob("*") if one.is_file())  # noqa: E731
    assert names() == ["index.html", "shared/js/dom.js"]
    write(own / "index.html", "another one")
    write(own / "app.js", "x")
    (shared / "js" / "dom.js").unlink()
    write(shared / "js" / "bridge.js", "y")
    assemble(tmp_path / "app", tmp_path / "shared")
    assert names() == ["app.js", "index.html", "shared/js/bridge.js"] and (out / "index.html").read_text("utf-8") == "another one"


def test_a_window_is_always_where_someone_can_see_it():
    from shell.window import MonitorFromPoint, Window, wintypes

    window = Window.__new__(Window)
    work = Window._work(MonitorFromPoint(wintypes.POINT(0, 0), 1))
    left, top, width, height, zoomed = window._where(None, None)
    assert width >= 900 and height >= 560 and not zoomed
    # Remembered from a screen that is not there any more, or larger than this one.
    far = window._where(None, {"rect": [90000, 90000, 91000, 90800], "zoomed": True})
    assert far[0] >= -8 and far[1] >= 0 and far[2] < 5000
    huge = window._where(None, {"rect": [work.left - 40, work.top - 90, work.right + 900, work.bottom + 900], "zoomed": True})
    assert huge[1] >= work.top and huge[2] <= work.right - work.left and huge[3] <= work.bottom - work.top and huge[4]


def test_settings_file_is_plain_json(app):
    app.settings.put(theme="light")
    assert json.loads((app.data / "settings.json").read_text("utf-8")) == {"theme": "light"}
