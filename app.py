"""RolloutLab: a deterministic, local canary policy simulator."""
from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STEPS = (5, 25, 50, 90)
SCENARIOS = ("healthy", "errors", "slow", "sparse")
ROOT = Path(__file__).resolve().parent
TOTAL_REQUESTS = 3000

@dataclass(frozen=True)
class Policy:
    min_samples: int = 100
    max_error_pct: float = 2.0
    max_p95_ratio: float = 1.4

    def __post_init__(self):
        if type(self.min_samples) is not int or not 10 <= self.min_samples <= 1000:
            raise ValueError("Minimum samples must be an integer from 10 to 1,000.")
        for value, low, high, label in (
            (self.max_error_pct, 0.5, 10, "Error limit (%)"),
            (self.max_p95_ratio, 1.0, 3.0, "p95 ratio limit"),
        ):
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{label} must be between {low:g} and {high:g}.")

@dataclass(frozen=True)
class Metrics:
    requests: int
    errors: int
    p95_ms: int

    @property
    def error_pct(self):
        return 100 * self.errors / self.requests

    def export(self):
        return {**asdict(self), "error_pct": round(self.error_pct, 3)}


def sample(rng: random.Random, requests: int, error_prob: float, median: float) -> Metrics:
    """Sample independent HTTP outcomes and end-to-end latency, in ms."""
    errors = sum(rng.random() < error_prob for _ in range(requests))
    values = sorted(round(rng.lognormvariate(math.log(median), 0.24)) for _ in range(requests))
    return Metrics(requests, errors, values[math.ceil(0.95 * requests) - 1])


def check(stable: Metrics, canary: Metrics, policy: Policy):
    """Return (action, codes). Equal-to-limit values pass."""
    if min(stable.requests, canary.requests) < policy.min_samples:
        return "pause", ["insufficient_data"]
    failures = []
    if canary.error_pct > policy.max_error_pct:
        failures.append("error_budget")
    if canary.p95_ms / stable.p95_ms > policy.max_p95_ratio:
        failures.append("latency_regression")
    return ("rollback", failures) if failures else ("continue", ["within_policy"])


def simulate(scenario: str, policy: Policy = Policy()):
    if scenario not in SCENARIOS:
        raise ValueError("Unknown scenario.")
    timeline = []
    for weight in STEPS:
        # Per-cohort seeds keep control samples identical across scenarios.
        # Neither cohort is measured at 100%: show a later promotion instead.
        n = 150 if scenario == "sparse" else TOTAL_REQUESTS
        candidate_n = n * weight // 100
        stable = sample(random.Random(2027000 + weight), n - candidate_n, 0.004, 95)
        canary = sample(
            random.Random(2027100 + weight),
            candidate_n,
            0.085 if scenario == "errors" and weight >= 25 else 0.004,
            210 if scenario == "slow" and weight >= 50 else 97,
        )
        decision, reasons = check(stable, canary, policy)
        timeline.append(dict(weight=weight, stable=stable.export(), canary=canary.export(),
                             p95_ratio=round(canary.p95_ms / stable.p95_ms, 3),
                             decision=decision, reasons=reasons))
        if decision != "continue":
            return dict(scenario=scenario, policy=asdict(policy), outcome=decision,
                        final_weight=0 if decision == "rollback" else weight, timeline=timeline)
    return dict(scenario=scenario, policy=asdict(policy), outcome="promote", final_weight=100, timeline=timeline)


class SimulationHandler(BaseHTTPRequestHandler):
    """Shared HTTP behavior for the local server and the Vercel function."""

    def respond(self, status, value, mime="application/json", headers=None):
        content = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def simulate_post(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 1 <= n <= 4096:
                raise ValueError("Send a JSON request of at most 4 KB.")
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict) or set(data) - {"scenario", "policy"}:
                raise ValueError("Send scenario and optional policy.")
            policy = data.get("policy", {})
            if not isinstance(policy, dict) or set(policy) - set(Policy.__dataclass_fields__):
                raise ValueError("Unknown policy field.")
            result = simulate(data.get("scenario"), Policy(**policy))
        except (ValueError, TypeError) as exc:
            return self.respond(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        self.respond(HTTPStatus.OK, result)

    def log_message(self, *_):
        pass


class Handler(SimulationHandler):
    """Local loopback server: static UI and simulation share one origin."""

    static = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
              "/app.js": ("app.js", "text/javascript")}

    def do_GET(self):
        if self.path in self.static:
            fn, mime = self.static[self.path]
            self.respond(HTTPStatus.OK, (ROOT / "static" / fn).read_bytes(), mime)
        elif self.path == "/health":
            self.respond(HTTPStatus.OK, {"status": "ok"})
        else:
            self.respond(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_POST(self):
        if self.path != "/api/simulate":
            return self.respond(HTTPStatus.NOT_FOUND, {"error": "Not found."})
        self.simulate_post()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8105)
    port = parser.parse_args().port
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"RolloutLab: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
