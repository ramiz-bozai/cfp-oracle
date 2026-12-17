"""Automation preflight: decide whether a game-day session is needed this hour.

Fires a session when a playoff game has gone final but is not yet in the ledger, or when a game
with known teams kicks off within LOCK_WINDOW and its picks are missing or stale.
Standard library only; reads $EVENT_FILE/$STATE_FILE, writes the decision to $OUTPUT_FILE.
"""
import json
import os
import time
import urllib.request
from datetime import datetime

LEDGER_URL = os.environ.get("LEDGER_URL") or "https://raw.githubusercontent.com/ramiz-bozai/cfp-oracle/main/src/data/ledger.json"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event="
LOCK_WINDOW = 4 * 3600
STALE = 12 * 3600
REFIRE_AFTER = 3 * 3600

# slot id, ESPN event id, feeds (team id or winner of slot)
SLOTS = [
    ("R1A", "401874295", [("team", "252"), ("team", "84")]),
    ("R1B", "401874296", [("team", "2633"), ("team", "2294")]),
    ("R1C", "401874297", [("team", "251"), ("team", "68")]),
    ("R1D", "401874298", [("team", "2390"), ("team", "2641")]),
    ("PEACH", "401874342", [("team", "61"), ("winnerOf", "R1A")]),
    ("ROSE", "401874321", [("team", "154"), ("winnerOf", "R1C")]),
    ("COTTON", "401874320", [("team", "87"), ("winnerOf", "R1B")]),
    ("FIESTA", "401874299", [("team", "254"), ("winnerOf", "R1D")]),
    ("ORANGE", "401874300", [("winnerOf", "PEACH"), ("winnerOf", "ROSE")]),
    ("SUGAR", "401874301", [("winnerOf", "COTTON"), ("winnerOf", "FIESTA")]),
    ("FINAL", "401874322", [("winnerOf", "ORANGE"), ("winnerOf", "SUGAR")]),
]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "cfp-oracle-preflight", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def ts(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def main():
    now = time.time()
    state = {}
    if os.path.exists(os.environ.get("STATE_FILE", "")):
        try:
            state = json.load(open(os.environ["STATE_FILE"]))
        except Exception:
            state = {}
    fired = {k: v for k, v in state.get("fired", {}).items() if now - v < 7 * 86400}

    try:
        ledger = get(f"{LEDGER_URL}?t={int(now)}")
    except Exception as e:  # ledger not on main yet: run so the session can create it
        print(f"ledger fetch failed: {e}")
        ledger = {}
    results, picks = ledger.get("results", {}), ledger.get("picks", {})

    due = []
    for slot, event, feeds in SLOTS:
        teams = [v if k == "team" else results.get(v, {}).get("winner") for k, v in feeds]
        try:
            comp = get(ESPN + event)["header"]["competitions"][0]
        except Exception as e:  # one bad event should not block the rest
            print(f"{slot}: status fetch failed: {e}")
            continue
        st = comp["status"]["type"]
        kick = ts(comp["date"])
        if st.get("completed") and st.get("state") == "post" and slot not in results:
            due.append(f"final:{slot}")
        elif st.get("state") == "pre" and all(teams) and 300 < kick - now <= LOCK_WINDOW:
            lock = picks.get(slot)
            if not lock or ts(lock["lockedAt"]) < kick - STALE or {lock["a"], lock["b"]} != set(teams):
                due.append(f"lock:{slot}")

    todo = [k for k in due if now - fired.get(k, 0) > REFIRE_AFTER]
    if todo:
        for k in todo:
            fired[k] = now
        decision = {"run": True}
    else:
        decision = {"run": False, "reason": f"nothing due (pending in flight: {due})" if due else "nothing due"}

    json.dump({"fired": fired}, open(os.environ["STATE_FILE"], "w"))
    json.dump(decision, open(os.environ["OUTPUT_FILE"], "w"))
    print(json.dumps({"due": due, "todo": todo, "decision": decision}))


main()
