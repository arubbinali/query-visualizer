# Query Visualizer, September 2024

This is the first version, from September 2024. [The new version](../README.md) is on the front page of this repository.

A dark-themed desktop app for running MySQL queries and browsing tables, built with Python and CustomTkinter.

![Query Visualizer showing a query result](docs/screenshot.jpg)

## Features

- **DML Executor:** run any SQL statement and see the result or the MySQL error.
- **DQL Executor:** pick a database, list its tables, view a table, and see it refresh after each change.
- **Table Description:** choose a database and table from dropdowns to see its columns and rows.
- **Query history:** press <kbd>↑</kbd> to bring back your last query.
- **Scales to your screen**, with the Montserrat font bundled.

## Quick start

You need Windows, Python 3.10+ and [MySQL Server](https://dev.mysql.com/downloads/mysql/).

```powershell
git clone https://github.com/arubbinali/query-visualizer.git
cd query-visualizer/september-2024
python -m pip install -r requirements.txt
```

**1. Start the demo database** and leave it running:

```powershell
python demo/start_demo_server.py
```

**2. Open the app** in a second terminal:

```powershell
python main.py
```

Click **Dev tools**, then **DML Executor**, and try:

```sql
SELECT * FROM school.students;
```

The demo server keeps its own data folder and runs on port 3307, so your own databases aren't touched. It has no password because it only accepts connections from your computer. Add `--reset` to restore the sample data.

## Use your own MySQL server

Set these before starting the app. It signs in as `root`, and no password is ever stored in the code.

```powershell
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_PASSWORD = "your password"
python main.py
```

Queries run for real, including `DELETE` and `DROP`, so practise on the demo server first.

## Project structure

```text
september-2024/
├── main.py                     Window, navigation and page switching
├── DMLExecutor.py              Runs any SQL statement
├── DQLExecutor.py              Database and table viewer with data changes
├── MySQL/TableDescription.py   Schema viewer
├── passwords.py                Reads connection settings from the environment
├── demo/                       Demo server script and sample data
└── fonts/                      Montserrat (SIL Open Font License)
```

## Known limitations

- In the DQL Executor, `SELECT` queries fail and `INSERT`, `UPDATE` and `DELETE` run twice. Use the DML Executor for these.
- Windows only, because the bundled font is loaded through a Windows API.

## Credits

Built by [Arub bin Ali](https://github.com/arubbinali) and Ahmad in September 2024.
