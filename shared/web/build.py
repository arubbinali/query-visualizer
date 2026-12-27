"""Makes the versions of the apps for doaor.com:  python build.py <folder>

They are the same pages and the same Python as in the apps for Windows. Pyodide, which runs the
Python in the browser, comes from its own address and is not part of the folder.

    <folder>/<app>/index.html      the page of each app
    <folder>/files/<mark>/shared   what all of them use
    <folder>/files/<mark>/<app>    what only this one uses, with its Python in python.zip, and once more
                                   in python/ for reading it on the docs page

Browsers keep these files for hours. The mark is made of what stands in them, so it changes with
every change, and nobody ever gets old and new files together.
"""
import hashlib
import io
import posixpath
import re
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
CODE = SHARED.parent
APPS = {
    "query-visualizer": ("Runs SQL and shows exactly which rows it changes, with sample data to try it out.", ["sqlite3"], "mysql"),
    "mathlab-gui": ("Calculator, equations with their curves, digital storage, clock, timer, stopwatch, notepad and student form.", [], "mathlab"),
    "inheritance-calculator": ("Divides an inheritance into its shares while you add the family.", [], "inheritance"),
}
APPS = {name: about for name, about in APPS.items() if (CODE / name).is_dir()}  # a repository on GitHub holds only one
# Pyodide may be loaded and may run, and nothing else comes from outside. Some browsers hold the worker to this too.
POLICY = "; ".join((
    "default-src 'self'", "script-src 'self' 'wasm-unsafe-eval' https://cdn.jsdelivr.net", "connect-src 'self' https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "worker-src 'self' blob:", "object-src 'none'", "base-uri 'self'"))
SHELL = ("__init__.py", "app.py", "store.py")


def plain(path):
    """What stands in a file. Text always ends its lines in the same way."""
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n") if path.suffix in (".js", ".css", ".py", ".txt") else data


def python_of(app):
    """The Python of an app, by name."""
    here = CODE / app
    folders = sorted(one for one in here.iterdir() if (one / "__init__.py").exists() and one.name != "tests")
    return {"app.py": plain(here / "app.py"), **{f"{folder.name}/{one.name}": plain(one) for folder in folders for one in sorted(folder.glob("*.py"))}}


def packed(files):
    """Always packed in the same way, so that the file only changes with the code."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
        for name, data in files.items():
            pack.writestr(zipfile.ZipInfo(name, (2026, 12, 27, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def collect():
    """Every file but the pages, by its place."""
    files = {f"shared/{one.relative_to(SHARED / 'ui').as_posix()}": plain(one) for one in sorted((SHARED / "ui").rglob("*")) if one.is_file()}
    files.update({f"shared/js/{name}": plain(HERE / name) for name in ("python.worker.js", "ground.js")})
    for app in APPS:
        ui, python = CODE / app / "ui", python_of(app)
        for one in sorted(ui.rglob("*")):
            if one.is_file() and one.name != "index.html":
                data = plain(one)
                if one.suffix in (".js", ".css"):
                    data = data.replace(b'"./shared/', b'"../shared/').replace(b'"shared/', b'"../shared/')
                files[f"{app}/{one.relative_to(ui).as_posix()}"] = data
        files[f"{app}/icon.png"] = plain(CODE / app / "icon.png")
        files[f"{app}/python.zip"] = packed({**python, **{f"shell/{name}": plain(SHARED / "shell" / name) for name in SHELL}})
        files.update({f"{app}/python/{name}": data for name, data in python.items() if not name.endswith("__init__.py")})
    return files


def modules(name, files, found):
    """Every module that this one imports, however far away."""
    for said in re.findall(r'''^(?:import|export)[^;]*?from\s+"(\.[^"]+)"|^import\s+"(\.[^"]+)"''', files[name].decode(), re.M):
        other = posixpath.normpath(posixpath.join(posixpath.dirname(name), said[0] or said[1]))
        if other not in found:
            found.add(other)
            modules(other, files, found)
    return found


def page_of(app, files, there):
    about, packages, back = APPS[app]
    text = (CODE / app / "ui" / "index.html").read_text("utf-8")
    text = re.sub(r'(href|src)="(?!data:)(shared/)?', lambda one: f'{one[1]}="{there}/{one[2] or app + "/"}', text)
    text = text.replace('href="data:,"', f'href="{there}/{app}/icon.png"')
    loads = "\n".join(f'<link rel="modulepreload" href="{there}/{one}">' for one in [f"{app}/app.js", *sorted(modules(f"{app}/app.js", files, set()))])
    text = text.replace('<html lang="en">', f'<html lang="en" data-home="{app}" data-packages="{" ".join(packages)}" data-back="/works/projects.html#{back}">')
    text, found = re.subn('(http-equiv="Content-Security-Policy" content=")[^"]*', lambda one: one[1] + POLICY, text)
    if found != 1:
        raise SystemExit(f"{app}: its page has no policy that could be replaced")
    text = text.replace("<title>", f'<meta name="viewport" content="width=960">\n<meta name="robots" content="noindex">\n<meta name="description" content="{about}">\n<title>', 1)
    return text.replace("</title>", " | doaor</title>", 1).replace("</head>", f"{loads}\n</head>")


def build(out):
    out, files = Path(out).resolve(), collect()
    mark = hashlib.sha256(b"".join(name.encode() + data for name, data in sorted(files.items()))).hexdigest()[:8]
    for name in ("files", *APPS):
        shutil.rmtree(out / name, ignore_errors=True)
    pages = {f"{app}/index.html": page_of(app, files, f"../files/{mark}").encode() for app in APPS}
    for name, data in {**pages, **{f"files/{mark}/{name}": data for name, data in files.items()}}.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for part in ("shared", *APPS):
        print(part, f"{sum(len(data) for name, data in files.items() if name.startswith(part + '/')) / 1e3:.0f} kB")
    print("files are in", f"files/{mark}")


if __name__ == "__main__":
    build(sys.argv[1])
