# Query Visualizer

Run SQL and see exactly what it changes, row by row. Databases and tables stand on the side, the query on top, and below it what it answered.

- After INSERT, UPDATE or DELETE: which rows changed, the old values beside the new ones, and a slider between before and after. If that cannot be known for certain, it says so and shows the number of rows
- A question before UPDATE or DELETE without WHERE, and before DROP or TRUNCATE
- Results that stay smooth with 100,000 rows: sorting, finding, copying, CSV
- The structure of a table and its links to others
- Errors in plain words, with the original message of MySQL and the place in the query
- Sample data to explore without a server

## Start it

`Query Visualizer.exe`, or from here:

```powershell
python -m pip install mysql-connector-python
python app.py
```

It needs Python (made with 3.14). The window is the WebView2 that belongs to Windows 11. The password is used to connect and is neither stored nor logged.

| Key | |
|---|---|
| Enter | runs the query |
| Shift Enter | a new line |
| Up, Down | the query before, an empty query |
| Escape | stops, or goes back one step |
| Tab | takes the suggestion |
| Ctrl F, Ctrl S | find in the rows, save as CSV |
| Ctrl K | jump to a table, a database or an earlier query |

## Where things are

| | |
|---|---|
| `query_visualizer/server.py` | the connection to MySQL |
| `query_visualizer/demo.py` | the sample data: SQLite that answers the way MySQL would |
| `query_visualizer/changes.py` | which rows a query changes |
| `query_visualizer/sql.py` | reading queries |
| `query_visualizer/errors.py` | errors in plain words |
| `query_visualizer/results.py` | rows, sorted, filtered, copied, saved |
| `ui/` | the page |

## Tests

```powershell
python -m pytest tests
```

The tests against a real server are left out unless one is named. They create and drop the database `qv_test`:

```powershell
$env:QUERY_VISUALIZER_TEST = "127.0.0.1 3306 name"; $env:QUERY_VISUALIZER_TEST_PASSWORD = "..."; python -m pytest tests
```
