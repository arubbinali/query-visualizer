# Query Visualizer

A desktop app for Windows that runs SQL on a MySQL server and shows exactly which rows it changes, the old values beside the new ones.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/changes-light.webp">
  <img src="docs/changes-dark.webp" alt="An UPDATE in Query Visualizer. Four prices have changed, and each old price stands beside the new one">
</picture>

**[Download it for Windows](https://github.com/arubbinali/query-visualizer/releases/latest/download/Query-Visualizer.exe)**, [try it in your browser](https://doaor.com/demos/query-visualizer/), or [see it on doaor.com](https://doaor.com/works/projects.html#mysql).

This is the version of December 2026, built again from the beginning. The first version is still here, in [`september-2024`](september-2024).

## What it does

- **Every change, row by row.** After `INSERT`, `UPDATE` or `DELETE` you see which rows changed, and can slide between before and after. When that cannot be known for certain, it says so and shows how many rows were affected.
- **It asks first** before `UPDATE` or `DELETE` without `WHERE`, and before `DROP` or `TRUNCATE`, and says what will be affected.
- **Large results.** 100,000 rows stay smooth. Sort, search and copy them, or save them as CSV.
- **The structure of a table.** Its columns, types and keys, with lines to the tables it belongs to.
- **Errors in plain words**, with the original message from MySQL and the place in the query.
- **Sample data**, to try everything without a server.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/structure-light.webp">
  <img src="docs/structure-dark.webp" alt="The structure of a table called orders, with lines to the tables products and customers">
</picture>

## Start it

Download [`Query-Visualizer.exe`](https://github.com/arubbinali/query-visualizer/releases/latest/download/Query-Visualizer.exe) and open it. Nothing has to be installed. It needs Windows 11, or Windows 10 with Microsoft's [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

The file is not signed, so Windows may ask before it opens it for the first time: **More info**, then **Run anyway**.

To start it from the source you need Windows and Python 3.12 or newer:

```powershell
git clone https://github.com/arubbinali/query-visualizer.git
cd query-visualizer
python -m pip install -r requirements.txt
python query-visualizer/app.py
```

Choose the sample data, or connect to your own MySQL server. The password is only used to connect, it is never stored or logged. On your own server queries run for real, `DELETE` and `DROP` too.

## Keys

| Key | What it does |
| --- | --- |
| <kbd>Enter</kbd> | Runs the query |
| <kbd>Shift</kbd> <kbd>Enter</kbd> | Starts a new line |
| <kbd>↑</kbd> <kbd>↓</kbd> | Brings back the query before, or clears it |
| <kbd>Esc</kbd> | Stops, or goes back one step |
| <kbd>Tab</kbd> | Takes the suggestion |
| <kbd>Ctrl</kbd> <kbd>F</kbd>, <kbd>Ctrl</kbd> <kbd>S</kbd> | Searches the rows, saves them as CSV |
| <kbd>Ctrl</kbd> <kbd>K</kbd> | Jumps to a table, a database or an earlier query |

## Project structure

```text
query-visualizer/
├── query-visualizer/        The app
│   ├── app.py               Start here
│   ├── query_visualizer/    Everything about SQL and MySQL, in Python
│   ├── ui/                  The page, in JavaScript and CSS
│   └── tests/
├── shared/                  The window, the look and the dust
└── september-2024/          The first version
```

`shared` is the same in [MathLab GUI](https://github.com/arubbinali/mathlab-gui) and the [Islamic Inheritance Calculator](https://github.com/arubbinali/islamic-inheritance-calculator).

## Tests

```powershell
python -m pip install pytest
python -m pytest query-visualizer shared
```

The tests against a real MySQL server run on GitHub for every change. [How to run them on your own](query-visualizer/README.md#tests).

## Make the .exe

```powershell
python -m pip install pyinstaller
python shared/build.py query-visualizer
```

## Credits

The first version was built by [Arub bin Ali](https://github.com/arubbinali) and Ahmad in September 2024. The letters are [Montserrat](https://github.com/JulietaUla/Montserrat), under the SIL Open Font License.
