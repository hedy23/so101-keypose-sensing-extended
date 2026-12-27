"""Read the signed-in Codex weekly window without making a model request."""
import json, math, os, subprocess, threading, time
from model_profile import cli_path

FLOOR = 40

class Hold(RuntimeError):
    pass

def remaining(response):
    if response.get("ordinaryUsageAllowed") is False:
        raise Hold("ordinary_usage_disabled")
    by_id = response.get("rateLimitsByLimitId") or {}
    bucket = by_id.get("codex") if by_id else response.get("rateLimits")
    if not bucket or bucket.get("limitId") not in (None, "codex"):
        raise Hold("codex_window_missing")
    if bucket.get("spendControlReached") or bucket.get("rateLimitReachedType"):
        raise Hold("usage_blocked")
    weekly = []
    for name in ("primary", "secondary"):
        w = bucket.get(name) or {}
        if w.get("windowDurationMins") != 10080:
            continue
        used = w.get("usedPercent")
        if type(used) not in (int, float) or not math.isfinite(used) or not 0 <= used <= 100:
            raise Hold("invalid_weekly_usage")
        reset = w.get("resetsAt")
        if not isinstance(reset, (float, int)) or reset <= time.time():
            raise Hold("stale_weekly_window")
        weekly.append(100 - used)
    if not weekly:
        raise Hold("weekly_window_missing")
    return min(weekly)

def check(value):
    if value <= FLOOR:
        raise Hold("weekly_floor")
    return value

def read():
    """Wait out a transient account-service outage without submitting a turn."""
    for delay in (0, 10, 30, 60, 120):
        if delay:
            time.sleep(delay)
        try:
            return _read_once()
        except Hold as exc:
            if str(exc) not in {"usage_read_error","usage_read_incomplete"} or delay==120:
                raise

def _read_once():
    env = {k:v for k,v in os.environ.items() if k not in ("OPENAI_API_KEY","CODEX_API_KEY")}
    with subprocess.Popen([cli_path(), "app-server", "--stdio", "--forced-login-method", "chatgpt"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", env=env, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        timer = threading.Timer(30,proc.kill)
        timer.start()
        def send(**obj):
            proc.stdin.write(json.dumps(obj)+"\n")
            proc.stdin.flush()
        def result(idx):
            for line in proc.stdout:
                r = json.loads(line)
                if r.get("id")==idx:
                    if "error" in r: raise Hold("usage_read_error")
                    return r["result"]
            raise Hold("usage_read_incomplete")
        try:
            send(id=1, method="initialize",params={"clientInfo":{"name":"thermal_bench","title":"MuJoCo","version":"1.0"}})
            result(1)
            send(method="initialized",params={})
            send(id=2, method="account/rateLimits/read",params={"excludeResetCreditDetails":True})
            return remaining(result(2))
        finally:
            timer.cancel()
            if proc.poll() is None: proc.terminate()

if __name__=="__main__":
    left=read()
    print("Weekly remaining (%)",left)
    check(left)
