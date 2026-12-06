# pull-relay

Put a self-hosted LLM (or any OpenAI-compatible agent) behind your website **without opening a single inbound port**.

```
browser ──HTTPS──▶ your web app ◀──long-poll── relay.py ──▶ local model API (127.0.0.1)
                    (any PaaS)                 (your VM)
```

I built this to run an AI agent on a free-tier cloud VM that only has IPv6 and no public ports, while the website lives on a separate PaaS. The VM dials out, so nothing on it is reachable from the internet.

## Why
- Free-tier / IPv6-only / NAT'd machines can't be reached directly
- No reverse proxy, tunnel service or open firewall rule needed
- Zero dependencies — Python standard library only

## Quick start
On the backend (or use `server_example.py`):
```bash
RELAY_KEY=$(openssl rand -hex 24) python3 server_example.py
```
On the VM:
```bash
sudo mkdir -p /opt/pull-relay && sudo cp relay.py /opt/pull-relay/
sudo tee /etc/pull-relay.env <<'X'
RELAY_BASE=https://your-site.example
RELAY_KEY=<same key as backend>
LOCAL_API=http://127.0.0.1:8642/v1
LOCAL_MODEL=default
X
sudo cp pull-relay.service /etc/systemd/system/ && sudo systemctl enable --now pull-relay
```
Then from the browser:
```js
const r = await fetch("/api/chat", {method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify({messages: [{role: "user", content: "hi"}]})});
console.log((await r.json()).reply);
```

## Protocol
| Call | Who | Body |
|---|---|---|
| `GET /api/relay/next?wait=20` | relay | → `{"job": {"id", "messages"}}` or `{"job": null}` |
| `POST /api/relay/result` | relay | `{"id", "code", "body"}` |
| `POST /api/chat` | browser | `{"messages": [...]}` → model reply |

Relay calls carry `X-Key`. Keep the key out of git.

## License
MIT
