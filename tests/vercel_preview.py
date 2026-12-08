"""Offline preview of the committed static output and function route, not Vercel's runtime."""
import json
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from api.simulate import handler

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
STATIC = ROOT / CONFIG["outputDirectory"]


class VercelPreviewHandler(handler, SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(STATIC))

    def do_GET(self):
        if urlsplit(self.path).path == "/api/simulate":
            return handler.do_GET(self)
        return SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self):
        if urlsplit(self.path).path == "/api/simulate":
            return handler.do_POST(self)
        self.send_error(404)
