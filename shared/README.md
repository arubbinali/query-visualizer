# What the three apps share

| | |
|---|---|
| `shell/` | the window: a plain Windows window around WebView2, written with `ctypes` |
| `ui/css/base.css` | colours, type and the parts every page is made of |
| `ui/js/dust/` | letters made of dust, taken over from doaor.com |
| `ui/js/field.js` | the dust behind an app. Each app says where its grains belong |
| `ui/js/ink.js` | light and dark, that pass into each other like ink |
| `ui/js/` | the opening, the bar, motion, menus, the finder, the way to Python |
| `ui/fonts/` | Montserrat (its licence is beside it), made with `make_font.py` |
| `web/` | the same apps for doaor.com: `python web/build.py <folder>`. The Python runs in the browser, with Pyodide |
| `icons/` | the three icons, drawn by `icons.py` |
| `build.py` | makes the .exe files |

## The window

`App` in `shell/app.py` opens the window and answers the page:

```python
app = App("Name", __file__)

@app.call("add")
def add(a, b):
    return a + b

app.run()
```

```js
import { call } from "./shared/js/bridge.js";
await call("add", { a: 1, b: 2 });
```

Each call runs beside the page, so slow work never holds it up. A call that takes `job` as its first argument can be stopped and can say how far it is. Files leave through Windows' own dialogs.

It uses no library for the window. pywebview was the first idea, but loading it with .NET takes one to two seconds before anything is on the screen. This one is there after about 0.15 seconds.

`python app.py --serve 4820` answers a normal browser instead, to look at a page while working on it.

## Tests

```powershell
python -m pytest tests
```
