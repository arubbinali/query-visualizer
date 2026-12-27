"""Makes the .exe files: python build.py [--folder] [app ...]

    python -m pip install pyinstaller mysql-connector-python
    python build.py                 all there are, each as one file at the top of the project
    python build.py mathlab-gui     only this one
    python build.py --folder        as a folder in code/<app>/dist, which starts a little sooner

Everything it needs on the way lies in <app>/build and can be deleted afterwards. In the repositories
on GitHub, where the app lies right at the top, the file is put into dist.
"""
import shutil
import subprocess
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent
CODE = SHARED.parent
TOP = CODE.parent if CODE.name == "code" else CODE / "dist"
VERSION = "2026.12.0.0"
APPS = {
    "query-visualizer": ("Query Visualizer", "Run SQL and see exactly what it changes"),
    "mathlab-gui": ("MathLab GUI", "Ten tools for mathematics, time and notes"),
    "inheritance-calculator": ("Inheritance Calculator", "Divides an inheritance into its shares"),
}
# Parts of Python that no app uses, and those that only the connection to MySQL needs.
LEAVE_OUT = ["tkinter", "unittest", "pydoc", "doctest", "pdb", "test", "setuptools", "pip", "numpy", "PIL", "matplotlib", "pytest", "asyncio", "multiprocessing", "curses", "http.server", "xmlrpc", "shell.serve", "shell.assemble", "_pydecimal", "cryptography", "dns", "gssapi", "fido2", "oci", "_wmi", "lib2to3"]
NO_NETWORK = ["ssl", "socket", "http", "urllib", "email", "smtplib", "ftplib", "hashlib", "_hashlib", "sqlite3", "uuid"]
MYSQL = ["mysql.connector.locales.eng.client_error"] + [f"mysql.connector.plugins.{one}" for one in ("caching_sha2_password", "mysql_native_password", "sha256_password", "mysql_clear_password")]
MYSQL_OUT = ["mysql.connector.aio", "mysql.connector.django", "mysql.vendor", "_mysql_connector", "mysqlx"] + [f"mysql.connector.plugins.authentication_{one}_client" for one in ("kerberos", "ldap_sasl", "oci", "openid_connect", "webauthn")]
SPEC = """
a = Analysis([{script!r}], pathex={paths!r}, binaries=[({loader!r}, '.')], datas=[({page!r}, 'ui'), ({icon!r}, '.')], hiddenimports={hidden!r}, excludes={out!r})
# These belong to Windows itself.
a.binaries = [one for one in a.binaries if not one[0].lower().startswith('api-ms-win-') and one[0].lower() != 'ucrtbase.dll']
pack = PYZ(a.pure)
about = dict(name={name!r}, icon={icon!r}, version={said!r}, console=False, upx=False, strip=False, debug=False)
if {folder!r}:
    exe = EXE(pack, a.scripts, [], exclude_binaries=True, **about)
    COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name={name!r})
else:
    exe = EXE(pack, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **about)
"""
ABOUT = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Arub bin Ali'), StringStruct('FileDescription', '{name}'), StringStruct('Comments', '{about}'),
    StringStruct('FileVersion', '{version}'), StringStruct('InternalName', '{name}'), StringStruct('LegalCopyright', 'Arub bin Ali, doaor.com'),
    StringStruct('OriginalFilename', '{name}.exe'), StringStruct('ProductName', '{name}'), StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)"""


def build(app, folder=False, to=None):
    sys.path.insert(0, str(SHARED))
    from shell.assemble import assemble

    name, about = APPS[app]
    here, work = CODE / app, CODE / app / "build"
    page = assemble(here, SHARED)
    work.mkdir(parents=True, exist_ok=True)
    said = work / "version.txt"
    said.write_text(ABOUT.format(numbers=VERSION.replace(".", ", "), name=name, about=about, version=VERSION), "utf-8")
    out = to or (here / "dist" if folder else TOP)
    server = app == "query-visualizer"
    spec = work / f"{name}.spec"
    spec.write_text(SPEC.format(
        script=str(here / "app.py"), paths=[str(SHARED), str(here)], loader=str(SHARED / "shell" / "WebView2Loader.dll"), page=str(page), icon=str(here / "icon.ico"),
        hidden=MYSQL if server else [], out=LEAVE_OUT + (MYSQL_OUT if server else NO_NETWORK), name=name, said=str(said), folder=folder), "utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "ERROR", "--distpath", str(out), "--workpath", str(work / "work"), str(spec)], check=True, cwd=work)
    shutil.rmtree(work / "work", ignore_errors=True)
    made = out / name / f"{name}.exe" if folder else out / f"{name}.exe"
    size = sum(each.stat().st_size for each in made.parent.rglob("*") if each.is_file()) if folder else made.stat().st_size
    print(f"{made}  {size / 1e6:.1f} MB", flush=True)
    return made


if __name__ == "__main__":
    chosen = [one for one in sys.argv[1:] if not one.startswith("-")] or [one for one in APPS if (CODE / one).is_dir()]
    for one in chosen:
        build(one, "--folder" in sys.argv)
