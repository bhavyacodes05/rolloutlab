import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import Handler, Metrics, Policy, SCENARIOS, ThreadingHTTPServer, check, simulate


class PolicyTests(unittest.TestCase):
    def test_all_scenarios_and_stop_points(self):
        expected = {
            "healthy": ("promote", 100, [5, 25, 50, 90], "within_policy"),
            "errors": ("rollback", 0, [5, 25], "error_budget"),
            "slow": ("rollback", 0, [5, 25, 50], "latency_regression"),
            "sparse": ("pause", 5, [5], "insufficient_data"),
        }
        for name in SCENARIOS:
            with self.subTest(scenario=name):
                run = simulate(name)
                self.assertEqual((run["outcome"], run["final_weight"],
                                  [s["weight"] for s in run["timeline"]],
                                  run["timeline"][-1]["reasons"][0]), expected[name])
                self.assertEqual(run, simulate(name))

    def test_sample_floor_applies_to_either_cohort(self):
        self.assertEqual(check(Metrics(99, 80, 20), Metrics(500, 40, 500), Policy())[0], "pause")
        self.assertEqual(check(Metrics(999, 0, 20), Metrics(9, 8, 500), Policy())[0], "pause")

    def test_equal_to_guardrails_passes(self):
        self.assertEqual(check(Metrics(100, 0, 100), Metrics(100, 2, 140), Policy())[0], "continue")

    def test_both_violations_reported(self):
        self.assertEqual(check(Metrics(100, 0, 100), Metrics(100, 3, 200), Policy()),
                         ("rollback", ["error_budget", "latency_regression"]))

    def test_changed_guardrail_changes_outcome(self):
        self.assertEqual(simulate("healthy", Policy(min_samples=151))["outcome"], "pause")
        self.assertEqual(simulate("errors", Policy(max_error_pct=10))["outcome"], "promote")


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, payload):
        return urlopen(Request(self.base + "/api/simulate", data=json.dumps(payload).encode(),
                               headers={"Content-Type": "application/json"}), timeout=5)

    def test_home_and_assets(self):
        for path, fragment in (("/", b"Would you ship it?"), ("/style.css", b".dashboard"), ("/app.js", b"/api/simulate")):
            with self.subTest(path=path), urlopen(self.base + path, timeout=5) as response:
                self.assertIn(fragment, response.read())

    def test_end_to_end_api(self):
        with self.post({"scenario": "slow"}) as response:
            result = json.load(response)
        self.assertEqual(result["outcome"], "rollback")
        self.assertEqual(result["timeline"][-1]["weight"], 50)

    def test_bad_requests_are_rejected(self):
        for payload in ({"scenario": "invalid"}, {"scenario": "healthy", "policy": {"min_samples": True}},
                        {"scenario": "healthy", "policy": {"arbitrary": 2}}, ["sparse"]):
            with self.subTest(payload=payload), self.assertRaises(HTTPError) as caught:
                self.post(payload)
            with caught.exception as error:
                self.assertEqual(error.code, 400)
                self.assertIn("error", json.load(error))


class VercelRouteTests(HTTPTests):
    @classmethod
    def setUpClass(cls):
        from vercel_preview import VercelPreviewHandler

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), VercelPreviewHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    def test_function_is_post_only(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.base + "/api/simulate", timeout=5)
        with caught.exception as error:
            self.assertEqual(error.code, 405)
            self.assertEqual(error.headers["Allow"], "POST")

    def test_repository_files_are_not_served(self):
        for path in ("/app.py", "/api/simulate.py", "/vercel.json"):
            with self.subTest(path=path), self.assertRaises(HTTPError) as caught:
                urlopen(self.base + path, timeout=5)
            with caught.exception as error:
                self.assertEqual(error.code, 404)
