# Run and verify RolloutLab

Python 3.10 or newer is the only runtime dependency.

### Windows

    py -3 app.py

### macOS and Linux

    python3 app.py

Open [localhost:8105](http://localhost:8105) in your browser. If port 8105 is busy, pass `--port 8115` and use that port instead. The server listens only on the loopback interface. Press Ctrl+C to stop it.

### Tests

    py -3 -m unittest discover -s tests -v

Use `python3` instead of `py -3` on macOS/Linux. The standard suite covers policy edge cases and the API. The optional browser suite requires Playwright and Chromium:

    py -3 -m pip install playwright
    py -3 -m playwright install chromium
    py -3 tests/browser_smoke.py

Set `CHROMIUM_PATH` to use an existing Chromium binary. The browser suite exercises all four scenarios, chart switching, stage inspection, same-scenario guardrail replay, and mobile layout.
