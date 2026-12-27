"""Makes the versions of the apps for doaor.com:  python build.py <folder>

They are the same pages and the same Python as in the apps for Windows. Pyodide, which runs the
Python in the browser, comes from its own address and is not part of the folder.

    <folder>/shared            what all apps use
    <folder>/<app>/index.html  each app, with its Python in python.zip
    <folder>/<app>/python/     the same Python once more, for reading it on the docs page
"""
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


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8", newline="\n")


def python_of(app, out):
    """The Python side, always packed in the same way, so that the file only changes with the code."""
    here = CODE / app
    files = {"app.py": here / "app.py", **{f"shell/{name}": SHARED / "shell" / name for name in SHELL}}
    for folder in sorted(one for one in here.iterdir() if (one / "__init__.py").exists() and one.name != "tests"):
        files.update({f"{folder.name}/{one.name}": one for one in sorted(folder.glob("*.py"))})
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
        for name, path in files.items():
            pack.writestr(zipfile.ZipInfo(name, (2026, 12, 27, 0, 0, 0)), path.read_text("utf-8").replace("\r\n", "\n").encode(), zipfile.ZIP_DEFLATED)


def text_of(app, out):
    here = CODE / app
    for one in [here / "app.py", *sorted(one for folder in here.iterdir() if (folder / "__init__.py").exists() for one in folder.glob("*.py"))]:
        if one.name != "__init__.py":
            put(out / one.relative_to(here), one.read_text("utf-8"))


def page_of(app, out):
    about, packages, back = APPS[app]
    text = (CODE / app / "ui" / "index.html").read_text("utf-8")
    name = re.search("<title>(.*?)</title>", text)[1]
    first = [f"{app}/{one.name}" for one in sorted((CODE / app / "ui").glob("*.js")) if one.name != "forms.js"]
    first += [f"shared/js/{one}" for one in sorted(modules(out / app / "app.js", out))]
    loads = "\n".join(f'<link rel="modulepreload" href="{"../" + one if one.startswith("shared") else one.split("/", 1)[1]}">' for one in first)
    text = text.replace('<html lang="en">', f'<html lang="en" data-home="{app}" data-packages="{" ".join(packages)}" data-back="/works/projects.html#{back}">')
    text, found = re.subn('(http-equiv="Content-Security-Policy" content=")[^"]*', lambda one: one[1] + POLICY, text)
    if found != 1:
        raise SystemExit(f"{app}: its page has no policy that could be replaced")
    text = text.replace("<title>", f'<meta name="viewport" content="width=960">\n<meta name="robots" content="noindex">\n<meta name="description" content="{about}">\n<title>', 1)
    text = text.replace("</title>", " | doaor</title>", 1).replace('href="data:,"', 'href="icon.png"')
    text = text.replace('"shared/', '"../shared/').replace("</head>", f"{loads}\n</head>")
    put(out / app / "index.html", text)
    return name


def modules(first, out, found=None):
    """Every shared module that the page imports, however far away."""
    found = set() if found is None else found
    for said in re.findall(r'''^(?:import|export)[^;]*?from\s+"(\.[^"]+)"|^import\s+"(\.[^"]+)"''', first.read_text("utf-8"), re.M):
        path = (first.parent / (said[0] or said[1])).resolve()
        name = path.relative_to(out.resolve()).as_posix()
        if name in found:
            continue
        found.add(name)
        modules(path, out, found)
    return {one.removeprefix("shared/js/") for one in found if one.startswith("shared/js/")} if first.name == "app.js" else found


def build(out):
    out = Path(out).resolve()
    for name in ("shared", *APPS):
        shutil.rmtree(out / name, ignore_errors=True)
    shutil.copytree(SHARED / "ui", out / "shared", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("python.worker.js", "ground.js"):
        shutil.copy2(HERE / name, out / "shared" / "js" / name)
    for app in APPS:
        ui = CODE / app / "ui"
        for one in ui.rglob("*"):
            if one.is_dir() or one.name == "index.html":
                continue
            to = out / app / one.relative_to(ui)
            if one.suffix in (".js", ".css"):
                put(to, one.read_text("utf-8").replace('"./shared/', '"../shared/').replace('"shared/', '"../shared/'))
            else:
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(one, to)
        shutil.copy2(CODE / app / "icon.png", out / app / "icon.png")
        python_of(app, out / app / "python.zip")
        text_of(app, out / app / "python")
    for app in APPS:
        print(page_of(app, out), f"{sum(one.stat().st_size for one in (out / app).rglob('*') if one.is_file()) / 1e3:.0f} kB")
    print("shared", f"{sum(one.stat().st_size for one in (out / 'shared').rglob('*') if one.is_file()) / 1e3:.0f} kB")


if __name__ == "__main__":
    build(sys.argv[1])
