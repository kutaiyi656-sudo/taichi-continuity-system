"""Replay the recorded G50T solution through the ARC-AGI-3 API.

Discovery used owned external memory, a second intelligence, and human
strategy changes across separate exploration cards. This file only replays
the final 343-action sequence (levels: 30, 32, 76, 32, 69, 49, 55), which
produced the official competition-mode scorecard
https://arcprize.org/scorecards/d77a82bc-9753-4a5d-8d7d-f18c01c6b657

Usage:
    python3 replay.py --check          # verify the sequence, no network
    ARC_API_KEY=... python3 replay.py --run
"""
import argparse, http.cookiejar, json, os, sys, urllib.request

BASE = "https://arcprize.org"
GAME_ID = "g50t-5849a774"
LEVEL_ACTIONS = [
    [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 5, 1, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4],
    [3, 3, 5, 2, 2, 2, 2, 3, 3, 3, 3, 1, 1, 3, 3, 5, 4, 1, 1, 1, 3, 3, 3, 3, 3, 3, 3, 2, 2, 4, 4, 4],
    [1, 1, 4, 4, 4, 4, 2, 4, 4, 4, 4, 4, 4, 2, 2, 2, 4, 5, 1, 1, 4, 4, 4, 4, 4, 4, 4, 2, 2, 4, 4, 4, 4, 4, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 5, 4, 1, 1, 4, 4, 4, 4, 4, 4, 4, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 1, 1, 1, 4, 4, 1, 1],
    [2, 2, 4, 2, 5, 2, 2, 4, 4, 1, 1, 4, 4, 2, 2, 2, 5, 1, 3, 3, 3, 2, 2, 2, 2, 2, 4, 4, 4, 3, 3, 3],
    [1, 2, 2, 4, 4, 4, 2, 2, 2, 5, 2, 4, 4, 4, 1, 1, 2, 2, 1, 2, 1, 2, 1, 1, 1, 1, 4, 4, 4, 4, 4, 4, 2, 2, 2, 5, 2, 4, 4, 4, 1, 1, 1, 4, 4, 4, 2, 2, 2, 2, 2, 1, 2, 1, 2, 1, 2, 1, 2, 4, 3, 2, 3, 3, 3, 3, 3, 1, 1],
    [3, 3, 1, 5, 3, 3, 1, 3, 3, 5, 3, 3, 2, 3, 3, 3, 3, 1, 1, 3, 3, 3, 2, 2, 2, 2, 2, 4, 4, 1, 2, 3, 3, 1, 1, 1, 1, 1, 4, 4, 4, 2, 2, 4, 4, 2, 2, 4, 4],
    [2, 2, 3, 4, 1, 1, 3, 3, 4, 1, 1, 3, 1, 1, 5, 2, 2, 4, 4, 1, 2, 1, 2, 1, 1, 1, 1, 3, 1, 1, 4, 4, 4, 5, 2, 2, 4, 4, 1, 2, 1, 2, 1, 1, 1, 1, 4, 4, 2, 2, 2, 2, 3, 3, 3],
]
ACTIONS = [a for level in LEVEL_ACTIONS for a in level]

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true", help="verify sequence only")
    p.add_argument("--run", action="store_true", help="replay via the API")
    args = p.parse_args()
    assert [len(x) for x in LEVEL_ACTIONS] == [30, 32, 76, 32, 69, 49, 55]
    assert len(ACTIONS) == 343 and all(a in (1, 2, 3, 4, 5) for a in ACTIONS)
    if args.check or not args.run:
        print("OK: 343 actions, levels 30/32/76/32/69/49/55")
        return 0
    key = os.environ.get("ARC_API_KEY")
    if not key:
        print("Set ARC_API_KEY first.", file=sys.stderr); return 2
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def post(path, payload):
        req = urllib.request.Request(BASE + path, method="POST",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "X-API-Key": key})
        with opener.open(req) as r:
            return json.loads(r.read() or b"{}")
    card = post("/api/scorecard/open", {"tags": ["taichi-continuity-system", "replay"],
                                        "competition_mode": True})
    card_id = card["card_id"]
    try:
        body = post("/api/cmd/RESET", {"game_id": GAME_ID, "card_id": card_id})
        guid = body.get("guid")
        for seq, action in enumerate(ACTIONS, 1):
            body = post(f"/api/cmd/ACTION{action}",
                        {"game_id": GAME_ID, "guid": guid,
                          "reasoning": json.dumps({"seq": seq, "mode": "replay"})})
            guid = body.get("guid", guid)
            if body.get("state") in ("WIN", "GAME_OVER"):
                print(seq, body.get("state"), "levels:", body.get("levels_completed"))
                break
    finally:
        print(json.dumps(post("/api/scorecard/close", {"card_id": card_id}), indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
