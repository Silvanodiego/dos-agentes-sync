import json, pathlib, subprocess, sys, hmac, time, sqlite3, urllib.request, urllib.error, socket, threading, math
from datetime import datetime
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
CFG = pathlib.Path.home() / ".antigravity-agent"
CLOUD_DB = CFG / "cloud_accounts.db"
TOKEN_FILE = CFG / "local_bridge_token"
MODELS = ["gemini-4-argon-high", "claude-sonnet-5-5-high", "claude-opus-5-5-high"]

def get_token():
    return TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else ""

REQUEST_BUDGET = 120
ATTEMPT_TIMEOUT = 45

def active_accounts():
    # Solo metadatos: no se leen token_json ni otros secretos de cuentas.
    with closing(sqlite3.connect(CLOUD_DB.as_uri() + "?mode=ro", uri=True, timeout=2)) as con:
        rows = con.execute("SELECT id, email FROM accounts WHERE status='active' "
                           "ORDER BY id LIMIT 4").fetchall()
    return rows or [(None, "default")]

def pick_account():
    return active_accounts()[0]

COOLDOWN_SECONDS = 120
TRANSIENT_COOLDOWN_SECONDS = 30

def bounded_timeout(value, default, minimum, maximum):
    if isinstance(value, bool):
        return default
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(maximum, value)) if math.isfinite(value) else default

def cooldown_for(reason):
    return COOLDOWN_SECONDS if reason == "http_429" else TRANSIENT_COOLDOWN_SECONDS

class AccountPool:
    """Per-account leases; upstream routes by X-Antigravity-Account-Id, not a global switch."""
    def __init__(self):
        self.condition = threading.Condition(threading.Lock())
        self.states = {}
        self.cursor = 0

    def acquire(self, accounts, deadline, excluded=()):
        with self.condition:
            while True:
                now = time.monotonic()
                if now >= deadline:
                    return None
                candidates = []
                for offset in range(len(accounts)):
                    index = (self.cursor + offset) % len(accounts)
                    account_id = accounts[index][0]
                    state = self.states.setdefault(account_id, {"ocupada": False, "cooldown_hasta": 0.0})
                    if account_id not in excluded and not state["ocupada"]:
                        candidates.append((index, state))
                for index, state in candidates:
                    if now >= state["cooldown_hasta"]:
                        state["ocupada"] = True
                        self.cursor = (index + 1) % len(accounts)
                        return index, accounts[index]
                if all(account[0] in excluded for account in accounts):
                    return None
                # All cooling: wake at the earliest expiry; never bypass a cooldown.
                cooling = [state["cooldown_hasta"] for _, state in candidates]
                delay = min(cooling) - now if cooling else deadline - now
                self.condition.wait(timeout=min(deadline - now, max(0.01, delay)))

    def release(self, account_id, failed=False, cooldown_seconds=COOLDOWN_SECONDS):
        with self.condition:
            state = self.states[account_id]
            if failed:
                state["cooldown_hasta"] = time.monotonic() + cooldown_seconds
            state["ocupada"] = False
            self.condition.notify_all()

POOL = AccountPool()
LOG_LOCK = threading.Lock()

def rotation_log(account, reason, next_account=None, *, initial=None, used=None, attempt_timeout=None):
    path = pathlib.Path(__file__).resolve().parent / "logs" / "bridge_8765.log"
    path.parent.mkdir(exist_ok=True)
    line = (f"{datetime.now().astimezone().isoformat(timespec='seconds')} "
            f"initial_account={initial or account} account={account} used_account={used or 'none'} "
            f"reason={reason} next_account={next_account or 'none'} "
            f"attempt_timeout={attempt_timeout if attempt_timeout is not None else ATTEMPT_TIMEOUT}\n")
    with LOG_LOCK, path.open("a", encoding="utf-8") as log:
        log.write(line)

def ask_accounts(config, prompt, model=None, attempt_timeout_sec=None, total_timeout_sec=None):
    accounts = active_accounts()
    attempt_timeout = bounded_timeout(attempt_timeout_sec, ATTEMPT_TIMEOUT, 15, 120)
    total_timeout = bounded_timeout(total_timeout_sec, REQUEST_BUDGET, 30, 240)
    deadline = time.monotonic() + total_timeout
    url = "http://%s:%s/v1/chat/completions" % (config.get("host", "127.0.0.1"), config.get("port", 8045))
    last_error, initial, previous = "no_response", None, None
    tried = set()
    requested_models = [model] if model else MODELS
    while len(tried) < len(accounts):
        lease = POOL.acquire(accounts, deadline, tried)
        if lease is None:
            last_error = "request_deadline" if time.monotonic() >= deadline else last_error
            break
        index, (account_id, account_email) = lease
        number = index + 1
        initial = initial or number
        if previous:
            rotation_log(previous[0], previous[1], number, initial=initial, attempt_timeout=attempt_timeout)
        tried.add(account_id)
        failed, reason = False, "models_exhausted"
        try:
            for selected_model in requested_models:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    reason = "request_deadline"
                    break
                payload = json.dumps({"model": selected_model, "messages": [{"role": "user", "content": str(prompt)}]}).encode("utf-8")
                headers = {"Content-Type": "application/json", "X-Antigravity-Account-Id": str(account_id or "")}
                if config.get("api_key"):
                    headers["Authorization"] = "Bearer " + config["api_key"]
                request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
                try:
                    with urllib.request.urlopen(request, timeout=min(attempt_timeout, remaining)) as response:
                        actual_id = getattr(response, "headers", {}).get("x-antigravity-account-id") or account_id
                        body = json.loads(response.read().decode("utf-8", errors="replace"))
                        answer = body["choices"][0]["message"]["content"].strip()
                    if str(actual_id) != str(account_id):
                        # A pin must never silently use another leased account.
                        reason, failed = "upstream_account_mismatch", True
                        break
                    if answer:
                        rotation_log(number, "ok", initial=initial, used=number, attempt_timeout=attempt_timeout)
                        return 200, {"status": "ok", "model": body.get("model", selected_model),
                                     "account": account_email, "account_number": number,
                                     "account_id": actual_id, "initial_account": initial, "response": answer}
                    reason = "empty_response"
                except urllib.error.HTTPError as exc:
                    reason = f"http_{exc.code}"
                    exc.close()
                    if exc.code == 429 or 500 <= exc.code <= 599:
                        failed = True
                        break
                except (TimeoutError, socket.timeout):
                    reason, failed = "timeout", True
                    break
                except urllib.error.URLError as exc:
                    reason = "timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout)) else "connection_error"
                    failed = True
                    break
                except (ValueError, KeyError, IndexError, TypeError):
                    reason = "invalid_response"
        finally:
            POOL.release(account_id, failed=failed, cooldown_seconds=cooldown_for(reason))
        last_error, previous = reason, (number, reason)
    if previous:
        rotation_log(previous[0], previous[1], initial=initial, attempt_timeout=attempt_timeout)
    return 502, {"status": "error", "error": "all_models_failed", "detail": last_error}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, data):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if data.get("account_number"):
            self.send_header("X-Antigravity-Account-Number", str(data["account_number"]))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        self.send(200, {"status": "ready", "port": 8765, "authenticated_execution": True, "version": 4, "account_pool": "parallel_per_request"})
    def do_POST(self):
        tok = get_token()
        if not tok or not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + tok):
            self.send(401, {"status": "error", "error": "unauthorized"}); return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n < 0 or n > 2097152: raise ValueError("request too large")
            data = json.loads(self.rfile.read(n).decode("utf-8", errors="replace"))
            if self.path == "/exec":
                tasks = json.loads((CFG / "local_bridge_tasks.json").read_text(encoding="utf-8"))
                task = tasks.get(data.get("task"))
                if not task:
                    self.send(403, {"status": "error", "error": "task_not_registered"}); return
                p = subprocess.run(task["argv"], cwd=task["cwd"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=min(int(task.get("timeout", 30)), 90), shell=False, creationflags=0x08000000)
                self.send(200, {"status": "ok" if p.returncode == 0 else "error", "exit_code": p.returncode, "stdout": p.stdout[-65536:], "stderr": p.stderr[-65536:]})
            elif self.path == "/ask":
                c = json.loads((CFG / "gui_config.json").read_text(encoding="utf-8")).get("proxy", {})
                code, result = ask_accounts(c, data["prompt"], data.get("model"),
                                            data.get("attempt_timeout_sec"), data.get("total_timeout_sec"))
                self.send(code, result)
            else:
                self.send(404, {"status": "error", "error": "not_found"})
        except subprocess.TimeoutExpired:
            self.send(504, {"status": "error", "error": "task_timeout"})
        except Exception as e:
            self.send(502, {"status": "error", "error": type(e).__name__, "detail": str(e)[:400]})

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
