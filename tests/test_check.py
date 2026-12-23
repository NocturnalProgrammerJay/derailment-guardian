"""Runs the whole check with a stand-in AI and a stand-in GitHub, so it needs no keys."""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Fake(BaseHTTPRequestHandler):
    score, broken, down, comments, titles, asked = 1, False, None, [], {}, []

    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def do_GET(self):
        if "/files" in self.path:
            return self.reply([{"filename": "text_utils.py", "status": "added", "patch": "+def reverse_string(text): ..."}])
        if "/comments" in self.path:
            return self.reply(Fake.comments)
        self.reply({"title": Fake.titles.get("now", "")})

    def do_PATCH(self):
        Fake.comments[0]["body"] = self.body()["body"]
        self.reply({})

    def do_POST(self):
        body = self.body()
        if "/comments" in self.path:
            Fake.comments.append({"id": 1, "body": body["body"], "user": {"type": "Bot"}})
            return self.reply({})
        if Fake.broken or (Fake.down and Fake.down in self.path):
            return self.reply({"error": {"code": 500, "message": "down", "status": "INTERNAL"}}, 500)
        prompt = json.dumps(body)
        Fake.asked.append(prompt)
        tools = [d["name"] for t in body.get("tools", []) for d in t.get("functionDeclarations", [])]
        answered = any("functionResponse" in p for p in body["contents"][-1]["parts"])
        part = {"text": "Done."}
        if tools and not answered:
            part = {"functionCall": {"name": tools[0], "args": {}}, "thoughtSignature": "c2lnbmVk"}
        elif "Scope Meter Bot" in prompt:
            part = {"text": json.dumps({"score": Fake.score, "reason": "Because.", "missing": ["derivatives()"], "extra": []})}
        self.reply({"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}]})


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def run_check(self, title, score=1, broken=False):
        Fake.score, Fake.broken, Fake.titles, Fake.asked = score, broken, {"now": title}, []
        with tempfile.TemporaryDirectory() as folder:
            event = Path(folder) / "event.json"
            event.write_text(json.dumps({"pull_request": {"number": 7, "title": title}}), encoding="utf-8")
            env = {**os.environ, "GITHUB_EVENT_PATH": str(event), "GITHUB_API_URL": self.url, "GITHUB_REPOSITORY": "a/b",
                   "GOOGLE_GEMINI_BASE_URL": self.url, "GEMINI_API_KEY": "none", "ATTEMPTS": "1", "PYTHONIOENCODING": "utf-8"}
            env.pop("JIRA_BASE_URL", None)
            env.pop("GOOGLE_API_KEY", None)
            return subprocess.run([sys.executable, "-m", "guardian.check"], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=110)

    def test_off_track_fails_and_comments(self):
        Fake.comments = []
        done = self.run_check("DER-1/improve-text", score=1)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr[-1500:])
        self.assertIn("Off track: 1 out of 10", Fake.comments[0]["body"])
        self.assertIn("calls fetch_jira_ticket", done.stdout)
        self.assertIn("calls get_pr_files", done.stdout)
        review = next(p for p in Fake.asked if "Scope Meter Bot" in p)
        self.assertIn("central difference", review)
        self.assertIn("reverse_string", review)

    def test_on_track_passes_and_updates_the_same_comment(self):
        Fake.comments = [{"id": 1, "body": "<!-- derailment-guardian -->old", "user": {"type": "Bot"}}]
        done = self.run_check("DER-1/derivatives", score=9)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr[-1500:])
        self.assertEqual(len(Fake.comments), 1)
        self.assertIn("On track: 9 out of 10", Fake.comments[0]["body"])

    def test_seven_is_not_enough(self):
        self.assertEqual(self.run_check("DER-1/partly", score=7).returncode, 1)

    def test_title_needs_a_real_ticket(self):
        self.assertEqual(self.run_check("improve text").returncode, 1)
        self.assertIn("no ticket called DER-99", self.run_check("DER-99/ghost").stdout)

    def test_backup_model_takes_over(self):
        Fake.comments, Fake.down = [], "gemini-3.5-flash-lite"
        try:
            done = self.run_check("DER-1/derivatives", score=9)
        finally:
            Fake.down = None
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr[-1500:])
        self.assertIn("gemini-3.1-flash-lite", Fake.comments[0]["body"])

    def test_broken_ai_is_not_a_verdict(self):
        Fake.comments = []
        done = self.run_check("DER-1/improve-text", broken=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("not a verdict", done.stdout)
        self.assertIn("looks cut short", done.stdout)
        self.assertEqual(Fake.comments, [])


if __name__ == "__main__":
    unittest.main()
