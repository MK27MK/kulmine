# greenhouse-report

The weekly report of the school greenhouse, https://greenhouse.example.

`python build.py` reads `weeks/*.json` and writes the pages into `site/`, which the web server serves from this repository after each push. `python -m unittest` runs the tests.

- `theme.json`: colours and font
- `templates/`: page and style
- `weeks/`: one file per week, filled in by the class on duty
