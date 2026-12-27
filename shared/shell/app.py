"""An app: its window, its page, and the functions of Python the page can call.

    app = App("Query Visualizer", __file__)

    @app.call("tables")
    def tables(job, database): ...

    app.run()

On the page: `await call("tables", { database })`. Every function runs in a thread of its own, so
the window never waits. Functions with the same `lane` run one after another.
"""
import inspect
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from .store import Store, folder_of

WEB = sys.platform == "emscripten"  # on a website: Python runs in the browser, without a window and without threads
if not WEB:
    from . import dialogs

SHARED = Path(__file__).resolve().parent.parent
HOST = "app.example"
GROUNDS = {"dark": (0, 0, 0), "light": (241, 241, 241)}


class Refused(Exception):
    """Something did not work out, and this is what to tell the person in front of the screen."""

    def __init__(self, message, **details):
        super().__init__(message)
        self.message, self.details = message, details


class Stopped(Exception):
    """The page does not want the answer any more."""


class Job:
    """One call of the page. Long work looks at it now and then."""

    def __init__(self, app, number):
        self.app, self.number = app, number
        self.stopped = threading.Event()
        self._ends = []

    def check(self):
        if self.stopped.is_set():
            raise Stopped()

    def on_stop(self, end):
        """`end` is called when the page gives up on the answer, from another thread."""
        self._ends.append(end)
        if self.stopped.is_set():
            end()

    def stop(self):
        self.stopped.set()
        for end in list(self._ends):
            try:
                end()
            except Exception:
                self.app.log.exception("Stopping a call")

    def tell(self, **data):
        self.app.emit("progress", {"call": self.number, **data})


class Here:
    """Where there are no threads, everything happens at once."""

    @staticmethod
    def submit(function, *given):
        function(*given)


class App:
    def __init__(self, name, file, size=None, least=(900, 560), single=False):
        self.name = name
        self.frozen = bool(getattr(sys, "frozen", False))
        self.here = Path(getattr(sys, "_MEIPASS", "")) if self.frozen else Path(file).resolve().parent
        self.size, self.least, self.single = size, least, single
        self.started = time.perf_counter()
        self.times = {}
        self.calls, self.lanes, self.jobs = {}, {}, {}
        self.window = None
        self.closing = []
        self.ears = []  # the test server listens here
        self._pool = None
        self._data = None
        self._log = None
        self._settings = None

    # What the app keeps

    @property
    def data(self):
        if self._data is None:
            self._data = folder_of(self.name)
        return self._data

    @property
    def settings(self):
        if self._settings is None:
            self._settings = Store(self.data / "settings.json", {"theme": "dark"})
        return self._settings

    @property
    def log(self):
        """Only what went wrong, and never what was typed."""
        if self._log is None:
            log = logging.getLogger(self.name)
            log.propagate = False
            log.setLevel(logging.INFO)
            file = self.data / "log.txt"
            if file.exists() and file.stat().st_size > 300_000:
                os.replace(file, file.with_name("log.old.txt"))
            if not WEB:
                kept = logging.FileHandler(file, encoding="utf-8", delay=True)
                kept.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
                log.addHandler(kept)
            if not self.frozen:
                log.addHandler(logging.StreamHandler())
            self._log = log
        return self._log

    def file(self, *parts):
        """A file that belongs to the app itself."""
        return self.here.joinpath(*parts)

    # The way between page and Python

    def call(self, name, lane=None):
        def keep(function):
            takes_job = next(iter(inspect.signature(function).parameters), None) == "job"
            self.calls[name] = (function, lane, takes_job)
            return function

        return keep

    def emit(self, event, data=None):
        message = {"event": event, "data": data}
        if self.window:
            self.window.send(message)
        for ear in self.ears:
            ear(message)

    def _run_in(self, lane):
        if WEB:
            return Here
        if lane is None:
            if self._pool is None:
                self._pool = ThreadPoolExecutor(8, thread_name_prefix="call")
            return self._pool
        if lane not in self.lanes:
            self.lanes[lane] = ThreadPoolExecutor(1, thread_name_prefix=lane)
        return self.lanes[lane]

    def dispatch(self, message, reply):
        """A message of the page. `reply` gets the answer, from whichever thread it is found in."""
        if "stop" in message:
            job = self.jobs.get(message["stop"])
            if job:
                job.stop()
            return
        number, name, given = message.get("id"), message.get("do"), message.get("with") or {}
        if name in self.calls:
            function, lane, takes_job = self.calls[name]
            job = self.jobs[number] = Job(self, number)
            self._run_in(lane).submit(self._work, function, takes_job, job, name, given, reply)
        else:
            reply({"id": number, "error": {"message": f"There is no function called {name}."}})

    def _work(self, function, takes_job, job, name, given, reply):
        try:
            job.check()
            answer = {"id": job.number, "ok": function(job, **given) if takes_job else function(**given)}
        except Stopped:
            answer = {"id": job.number, "stopped": True}
        except Refused as refused:
            answer = {"id": job.number, "error": {"message": refused.message, **refused.details}}
        except Exception as error:
            if job.stopped.is_set():
                answer = {"id": job.number, "stopped": True}
            else:
                self.log.exception("%s", name)
                answer = {"id": job.number, "error": {"message": "Something went wrong inside the app.", "original": f"{type(error).__name__}: {error}"}}
        finally:
            self.jobs.pop(job.number, None)
        reply(answer)

    # What every page needs from its window. These run in the window's own thread.

    def _shell(self, name, given):
        window = self.window
        if name == "minimise":
            window.minimise()
        elif name == "maximise":
            window.toggle()
        elif name == "close":
            window.close()
        elif name == "fullscreen":
            window.set_fullscreen(bool(given.get("on")))
        elif name == "frame":
            window.frame(given.get("maximise"))
        elif name == "menu":
            window.menu()
        elif name == "theme":
            theme = "light" if given.get("light") else "dark"
            self.settings.put(theme=theme)
            window.paint(GROUNDS[theme], theme == "light")
        elif name == "copy":
            return dialogs.copy(window.hwnd, str(given.get("text", "")))
        elif name == "paste":
            return dialogs.paste(window.hwnd)
        elif name == "open":
            dialogs.open_file(str(given.get("path")), bool(given.get("folder")))
        elif name == "waits":
            window.ask_page = lambda: self.emit("closing")
        elif name == "closed":
            window.finish()
        elif name == "ready":
            self.mark("page")
        elif name == "mark":
            self.mark(str(given.get("name")))
        return None

    def mark(self, name):
        self.times[name] = round((time.perf_counter() - self.started) * 1000)
        told = os.environ.get("ENHANCED_TIMES")
        if told:
            Path(told).write_text(json.dumps(self.times), "utf-8")

    def on_window(self, function):
        """Runs something in the window's thread and waits for it, from any other thread."""
        if self.window is None:
            return function()
        done = Future()

        def run():
            try:
                done.set_result(function())
            except Exception as error:
                done.set_exception(error)

        self.window.outbox_calls.append(run)
        self.window.wake_up()
        return done.result()

    def ask_save(self, title, name, kinds, folder=None):
        if WEB:
            return f"/out/{name}"  # what is put there becomes a download, see web/python.worker.js
        return self.on_window(lambda: dialogs.ask_save(self.window and self.window.hwnd, title, name, kinds, folder))

    def ask_open(self, title, kinds, folder=None):
        return self.on_window(lambda: dialogs.ask_open(self.window and self.window.hwnd, title, kinds, folder))

    def save(self, title, name, kinds, data, folder=None):
        """Asks where to put a file and writes it there. `data` may be a function that makes it.
        Gives back the path, or None if nobody wanted it after all."""
        from .store import write

        path = self.ask_save(title, name, kinds, folder)
        if not path:
            return None
        try:
            write(path, data() if callable(data) else data)
        except OSError as problem:
            raise Refused(f"The file could not be saved. {problem.strerror or ''}".strip()) from None
        return path

    def print_pdf(self, path, page):
        """Prints what the page has prepared for paper into a PDF."""
        import base64

        from .store import write

        done = Future()
        self.on_window(lambda: self.window.engine.ask("Page.printToPDF", json.dumps(page), lambda ok, text: done.set_result((ok, text))))
        ok, text = done.result(60)
        if not ok:
            raise Refused("The PDF could not be made.")
        try:
            write(path, base64.b64decode(json.loads(text)["data"]))
        except OSError as problem:
            raise Refused(f"The PDF could not be saved. {problem.strerror or ''}".strip()) from None

    # Starting

    def ui(self):
        """The folder with everything the page needs, the shared parts included."""
        if self.frozen:
            return self.here / "ui"
        from .assemble import assemble

        return assemble(self.here, SHARED)

    def _incoming(self, text):
        message = json.loads(text)
        name = message.get("do", "")
        if name.startswith("shell."):
            answer = self._shell(name[6:], message.get("with") or {})
            if message.get("id"):
                self.window.send({"id": message["id"], "ok": answer})
        else:
            self.dispatch(message, self.window.send)

    def run(self):
        if "--serve" in sys.argv:
            from .serve import serve

            serve(self, int(sys.argv[sys.argv.index("--serve") + 1]))
            return
        try:
            self._run()
        except Exception:
            self.log.exception("Starting")
            if not self.frozen:
                raise
            dialogs.say(self.name, f"This app could not start. What went wrong is written in\n{self.data / 'log.txt'}")
            os._exit(1)

    def _run(self):
        from . import window as frames

        frames.scale_aware()
        if self.single and not os.environ.get("ENHANCED_DATA") and frames.wake(self.name):
            return
        theme = self.settings.get("theme")
        light = theme == "light"
        place = self.settings.get("window")
        # python.exe would otherwise lend us its own icon in the taskbar.
        if not self.frozen:
            import ctypes

            ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(f"doaor.{self.name}"))
        threading.Thread(target=self.warm, daemon=True).start()
        folder = self.ui()

        def ready(window):
            self.mark("engine")
            window.engine.serve(HOST, str(folder))
            window.engine.go(f"https://{HOST}/index.html{'#light' if light else ''}")

        def closing(window):
            for end in self.closing:
                try:
                    end()
                except Exception:
                    self.log.exception("Closing")
            where = window.placement()
            if where:
                self.settings.put(window=where)

        def failed(result):
            dialogs.say(self.name, "This app shows its window with the Microsoft Edge WebView2 Runtime, which is part of Windows 11, and that did not start.\n\nInstalling the WebView2 Runtime from Microsoft again usually helps.")
            os._exit(1)

        loader = self.here / "WebView2Loader.dll" if self.frozen else SHARED / "shell" / "WebView2Loader.dll"
        icon = self.here / "icon.ico" if self.frozen else self.here / "icon.ico"
        self.window = frames.Window(
            self.name, self.name, str(icon) if icon.exists() else None, str(loader), str(self.data / "page"),
            GROUNDS["light" if light else "dark"], light, self.size, self.least, place, ARGUMENTS,
            on_ready=ready, on_message=self._incoming, on_closing=closing, on_failed=failed,
        )
        self.mark("window")
        self.window.loop()
        for job in list(self.jobs.values()):
            job.stop()
        os._exit(0)  # threads that still wait for a server must not keep the app alive

    def warm(self):
        """Things that can be loaded while the engine starts. Each app adds its own."""


# Nothing is fetched, reported or looked up. The rest keeps the picture smooth.
ARGUMENTS = " ".join((
    "--disable-background-networking", "--disable-component-update", "--disable-domain-reliability", "--disable-sync",
    "--no-first-run", "--no-pings", "--autoplay-policy=no-user-gesture-required",
    "--disable-features=msSmartScreenProtection,ElasticOverscroll,OverscrollHistoryNavigation,Translate,msWebOOUI,msPdfOOUI,HardwareMediaKeyHandling",
))

