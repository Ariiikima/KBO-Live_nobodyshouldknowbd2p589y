#!/usr/bin/env python3
"""역대 정규시즌 최종 순위 → data/rank-history.json (팀 페이지 '과거 순위' 그래프)
  python3 scripts/fetch_history.py 2015 2025
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from fetch_season import standings  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def main():
    a = int(sys.argv[1]) if len(sys.argv) > 1 else 2015
    b = int(sys.argv[2]) if len(sys.argv) > 2 else 2025
    path = os.path.join(ROOT, "data", "rank-history.json")
    try:
        out = json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        out = {}
    for y in range(a, b + 1):
        try:
            st = standings(y)
        except Exception as e:  # noqa: BLE001
            print(y, "실패", e)
            continue
        if st:
            out[str(y)] = {r["team"]: [r["rank"], r["w"], r["l"], r["d"]] for r in st}
            print(y, [(r["rank"], r["team"]) for r in st])
        time.sleep(1)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("JSON", json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
