#!/usr/bin/env python3
"""한 시즌 정규시즌 전체 일정을 KBO 공식 사이트에서 가져와 data/schedule-<연도>.json 으로 저장한다.
우천 취소·편성 변경을 반영하려고 주 1회(시즌 중엔 매일) 다시 받는다."""
import json
import os
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))
from fetch_kbo import kbo_games  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def main(year):
    d, end = date(year, 3, 1), date(year, 11, 30)
    games, empty_run = [], 0
    while d <= end:
        try:
            gs = [g for g in kbo_games(d) if g.get("sr") in (0, "0")]
        except Exception as e:  # noqa: BLE001
            print("실패", d, repr(e)[:100])
            gs = []
        for g in gs:
            games.append({"id": g["id"], "date": g["date"], "time": g["time"], "away": g["away"], "home": g["home"],
                          "park": g["park"], "tv": g.get("tv", ""), "state": g["state"],
                          "as": g["as"], "hs": g["hs"], "note": g.get("note", "")})
        # 시즌이 끝나고 3주 넘게 경기가 없으면 중단
        empty_run = 0 if gs else empty_run + 1
        if games and empty_run > 21:
            break
        d += timedelta(days=1)
        time.sleep(0.2)
    print(year, "정규시즌", len(games), "경기")
    if not games:
        return
    path = os.path.join(ROOT, "data", f"schedule-{year}.json")
    try:
        old = json.load(open(path, encoding="utf-8")).get("games")
    except Exception:  # noqa: BLE001
        old = None
    if old == games:
        print("변경 없음")
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"year": year, "games": games}, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else date.today().year + (1 if date.today().month >= 11 else 0))
