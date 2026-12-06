#!/usr/bin/env python3
"""pull-relay: expose a local OpenAI-compatible chat API to your website
without opening any inbound port.

The VM long-polls your web backend over HTTPS for chat jobs, forwards each one
to the local model server, and posts the answer back. Works behind NAT,
on IPv6-only free-tier VMs, and anywhere you can't (or don't want to) open ports.

Config (environment variables):
  RELAY_BASE      your web backend, e.g. https://example.com
  RELAY_KEY       shared secret sent as X-Key
  LOCAL_API       local OpenAI-compatible base, default http://127.0.0.1:8642/v1
  LOCAL_API_KEY   bearer key for the local API (optional)
  LOCAL_MODEL     model name, default "default"
"""
import json, os, threading, time, urllib.error, urllib.request

BASE = os.environ["RELAY_BASE"].rstrip("/")
KEY = os.environ["RELAY_KEY"]
LOCAL_API = os.environ.get("LOCAL_API", "http://127.0.0.1:8642/v1").rstrip("/")
LOCAL_KEY = os.environ.get("LOCAL_API_KEY", "")
MODEL = os.environ.get("LOCAL_MODEL", "default")


def backend(method, path, obj=None, timeout=40):
    data = json.dumps(obj).encode() if obj is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={
        "X-Key": KEY, "Content-Type": "application/json", "User-Agent": "pull-relay/1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def chat(messages):
    body = json.dumps({"model": MODEL, "stream": False, "messages": messages}).encode()
    headers = {"Content-Type": "application/json"}
    if LOCAL_KEY:
        headers["Authorization"] = "Bearer " + LOCAL_KEY
    req = urllib.request.Request(LOCAL_API + "/chat/completions", data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            out = json.loads(r.read())
        text = (((out.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        return (200, {"reply": text}) if text else (502, {"error": "empty reply"})
    except urllib.error.HTTPError as e:
        return 502, {"error": "model error %s" % e.code}
    except Exception as e:
        return 504, {"error": "timeout: " + repr(e)[:100]}


def handle(job):
    code, obj = chat(job.get("messages") or [])
    for _ in range(3):
        try:
            backend("POST", "/api/relay/result", {"id": job["id"], "code": code, "body": obj})
            return
        except Exception:
            time.sleep(3)


def main():
    print("pull-relay: polling", BASE)
    while True:
        try:
            job = backend("GET", "/api/relay/next?wait=20").get("job")
            if job:
                threading.Thread(target=handle, args=(job,), daemon=True).start()
        except Exception:
            time.sleep(10)


if __name__ == "__main__":
    main()
