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

## Host on Vercel

Import this repository as one [Vercel Project](https://vercel.com/new). Set the project root to the repository root and select **Other** as the framework preset. Leave Build Command and Install Command at their defaults (there are no build or package steps), and leave Output Directory to the committed configuration, which sets it to **static**. No project environment variables, secrets, or database are required.

Vercel serves the existing HTML, CSS, and JavaScript from the output directory, while the [Python Function](https://vercel.com/docs/functions/runtimes/python/api-directory) at `/api/simulate` imports the same simulation handler as the local CLI. Requests do not change server-side state; pinned results live in browser memory.

After deployment, open the generated URL, choose “Latency spike at 50%,” and run the rollout. The dashboard should show “Rolled back” and a 50% final measured stage. Then choose “Sparse traffic at 5%” and verify it shows “Paused” with 5% canary traffic.

To exercise the deployed route shape without a Vercel account, run the optional browser suite against the configured static directory and Python handler:

    py -3 tests/browser_smoke.py --vercel

This runs locally; it does not provision or deploy a service.
