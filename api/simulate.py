"""Vercel Function: stateless canary simulations at POST /api/simulate."""

from http import HTTPStatus

from app import SimulationHandler


class handler(SimulationHandler):
    def do_POST(self):
        self.simulate_post()

    def do_GET(self):
        self.respond(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Use POST."},
                     headers={"Allow": "POST"})
