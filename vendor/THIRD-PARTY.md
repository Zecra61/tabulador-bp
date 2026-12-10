# Third-party packages in `vendor/wheels/`

These wheels are redistributed unmodified so the app can be installed without
internet access. Each wheel contains its own licence file in its
`*.dist-info/` folder. All of them allow redistribution.

| Package | Version | Licence | Used for |
|---|---|---|---|
| Flask | 3.1.3 | BSD-3-Clause | web app |
| Werkzeug | 3.1.9 | BSD-3-Clause | Flask dependency |
| Jinja2 | 3.1.6 | BSD-3-Clause | Flask dependency |
| MarkupSafe | 3.0.4 (cp311, win_amd64) | BSD-3-Clause | Flask dependency |
| itsdangerous | 2.2.0 | BSD-3-Clause | Flask dependency |
| click | 8.5.1 | BSD-3-Clause | Flask dependency |
| blinker | 1.9.0 | MIT | Flask dependency |
| colorama | 0.4.6 | BSD-3-Clause | click dependency (Windows) |
| waitress | 3.0.2 | ZPL 2.1 | local web server |
| openpyxl | 3.1.5 | MIT | Excel export |
| et_xmlfile | 2.0.0 | MIT | openpyxl dependency |
| pytest | 9.2.0 | MIT | tests (development only) |
| pluggy | 1.7.0 | MIT | pytest dependency |
| iniconfig | 2.3.1 | MIT | pytest dependency |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | pytest dependency |
| Pygments | 2.21.0 | BSD-2-Clause | pytest dependency |
| ruff | 0.17.5 (win_amd64 binary) | MIT | linter (development only) |
