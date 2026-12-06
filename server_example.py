#!/usr/bin/env python3
"""Minimal backend side for pull-relay (stdlib only).

POST /api/chat            browser -> {"messages":[...]}  waits for the relay's answer
GET  /api/relay/next      relay long-polls for a job   (X-Key required)
POST /api/relay/result    relay posts the answer       (X-Key required)
"""
import json, os, queue, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ.get("RELAY_KEY", "change-me")
jobs = queue.Queue()
waiting = {}  # id -> (Event, result holder)


class H(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path.startswith("/api/relay/next"):
            if self.headers.get("X-Key") != KEY:
                return self._json(403, {"error": "forbidden"})
            try:
                return self._json(200, {"job": jobs.get(timeout=20)})
            except queue.Empty:
                return self._json(200, {"job": None})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/chat":
            jid = uuid.uuid4().hex
            ev, holder = threading.Event(), {}
            waiting[jid] = (ev, holder)
            jobs.put({"id": jid, "messages": self._body().get("messages", [])})
            ok = ev.wait(240)
            waiting.pop(jid, None)
            return self._json(holder.get("code", 504) if ok else 504, holder.get("body", {"error": "relay offline"}))
        if self.path == "/api/relay/result":
            if self.headers.get("X-Key") != KEY:
                return self._json(403, {"error": "forbidden"})
            r = self._body()
            ev, holder = waiting.get(r.get("id"), (None, None))
            if ev:
                holder.update(code=r.get("code", 200), body=r.get("body"))
                ev.set()
            return self._json(200, {"ok": True})
        self._json(404, {"error": "not found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever()
