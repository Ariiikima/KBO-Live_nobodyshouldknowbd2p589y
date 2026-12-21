#!/usr/bin/env python3
"""경기 상세 기록(박스스코어)을 KBO 공식 사이트에서 가져와 data/games/<경기ID>.json 으로 저장한다.

사용:
  python fetch_games.py box 20261108KTSS0 7      # 경기 하나
  python fetch_games.py post 2026                 # 그 해 포스트시즌 전 경기 목록 + 상세
"""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

ROOT = os.path.join(os.path.dirname(__file__), "..")
GDIR = os.path.join(ROOT, "data", "games")
BASE = "https://www.koreabaseball.com"
H = {"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)", "Referer": BASE + "/Schedule/GameCenter/Main.aspx",
     "X-Requested-With": "XMLHttpRequest"}
KCODE = {"KT": "kt", "SS": "ss", "HT": "kia", "LG": "lg", "OB": "ds", "SK": "ssg", "LT": "lt",
         "NC": "nc", "HH": "hh", "WO": "kw"}


def post(path, data):
    req = urllib.request.Request(BASE + path, data=urllib.parse.urlencode(data).encode(), headers=H)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()


def table(v):
    t = json.loads(v) if isinstance(v, str) else (v or {})
    head = [[txt(c.get("Text")) for c in h.get("row", [])] for h in t.get("headers", [])]
    rows = [[txt(c.get("Text")) for c in r.get("row", [])] for r in t.get("rows", [])]
    return head, rows


def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def box(gid, sr):
    season = gid[:4]
    sb = post("/ws/Schedule.asmx/GetScoreBoardScroll", {"leId": "1", "srId": sr, "seasonId": season, "gameId": gid})
    bx = post("/ws/Schedule.asmx/GetBoxScoreScroll", {"leId": "1", "srId": sr, "seasonId": season, "gameId": gid})
    if str(bx.get("code")) != "100":
        raise RuntimeError(bx.get("msg"))
    _, line = table(sb.get("table2"))
    _, rheb = table(sb.get("table3"))
    inn = int(bx.get("realMaxInning") or sb.get("maxInning") or 9)
    out = {
        "id": gid, "date": str(sb.get("G_DT") or ""), "park": sb.get("S_NM") or "",
        "crowd": sb.get("CROWD_CN") or "", "start": sb.get("START_TM") or "", "end": sb.get("END_TM") or "",
        "dur": sb.get("USE_TM") or "", "inn": inn, "etc": [],
    }
    sides = ("away", "home")
    for i, side in enumerate(sides):
        code = sb.get("AWAY_ID" if i == 0 else "HOME_ID")
        ln = line[i] if i < len(line) else []
        rh = rheb[i] if i < len(rheb) else []
        out[side] = {"team": KCODE.get(code, code), "line": [x for x in ln[:max(inn, 9)]],
                     "r": num(rh[0]) if len(rh) > 0 else None, "h": num(rh[1]) if len(rh) > 1 else None,
                     "e": num(rh[2]) if len(rh) > 2 else None, "b": num(rh[3]) if len(rh) > 3 else None,
                     "bat": [], "pit": []}
    for i, grp in enumerate((bx.get("arrHitter") or [])[:2]):
        _, who = table(grp.get("table1"))
        _, inns = table(grp.get("table2"))
        _, tot = table(grp.get("table3"))
        bat = []
        for j, w in enumerate(who):
            t = tot[j] if j < len(tot) else []
            name = w[2] if len(w) > 2 else ""
            if not name or name in ("합계", "TOTAL", "팀합계"):
                continue
            bat.append({"o": w[0], "pos": w[1] if len(w) > 1 else "", "n": name,
                        "ab": num(t[0]) if len(t) > 0 else "", "hit": num(t[1]) if len(t) > 1 else "",
                        "rbi": num(t[2]) if len(t) > 2 else "", "run": num(t[3]) if len(t) > 3 else "",
                        "avg": t[4] if len(t) > 4 else "",
                        "pa": [x for x in (inns[j] if j < len(inns) else [])[:inn]]})
        out[sides[i]]["bat"] = bat
    for i, grp in enumerate((bx.get("arrPitcher") or [])[:2]):
        head, rows = table(grp.get("table"))
        cols = head[0] if head else []
        idx = {c: k for k, c in enumerate(cols)}

        def g(r, c):
            k = idx.get(c)
            return r[k] if k is not None and k < len(r) else ""
        pit = []
        for r in rows:
            n = g(r, "선수명")
            if not n or n in ("합계", "TOTAL", "팀합계"):
                continue
            pit.append({"n": n, "app": g(r, "등판"), "res": g(r, "결과"), "ip": g(r, "이닝"), "bf": num(g(r, "타자")),
                        "np": num(g(r, "투구수")), "hit": num(g(r, "피안타")), "hr": num(g(r, "홈런")),
                        "bb": num(g(r, "4사구")), "so": num(g(r, "삼진")), "run": num(g(r, "실점")),
                        "er": num(g(r, "자책")), "era": g(r, "평균자책점")})
        out[sides[i]]["pit"] = pit
    _, etc = table(bx.get("tableEtc"))
    out["etc"] = [[r[0], r[1]] for r in etc if len(r) >= 2 and r[1]]
    return out


def save_box(gid, sr):
    """상세 기록을 저장. 내용이 바뀌었으면 True."""
    b = box(gid, sr)
    path = os.path.join(GDIR, f"{gid}.json")
    try:
        old = json.load(open(path, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = None
    if old == b:
        return False
    os.makedirs(GDIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(b, f, ensure_ascii=False, separators=(",", ":"))
    return True


def day_games(d, sr="0,1,3,4,5,6,7,8,9"):
    j = post("/ws/Main.asmx/GetKboGameList", {"leId": "1", "srId": sr, "date": d.strftime("%Y%m%d")})
    return j.get("game") or []


def postseason(year):
    games = []
    d, end = date(year, 10, 1), date(year, 11, 20)
    while d <= end:
        try:
            for g in day_games(d, "3,4,5,7"):
                st = str(g.get("GAME_STATE_SC") or "")
                cancel = str(g.get("CANCEL_SC_ID") or "0") not in ("0", "")
                games.append({"id": g["G_ID"], "sr": g.get("SR_ID"), "sc": g.get("GAME_SC_NM") or "",
                              "date": d.isoformat(), "away": KCODE.get(g.get("AWAY_ID")), "home": KCODE.get(g.get("HOME_ID")),
                              "as": num(g.get("T_SCORE_CN")), "hs": num(g.get("B_SCORE_CN")), "park": g.get("S_NM") or "",
                              "state": "취소" if cancel else {"3": "종료", "2": "진행"}.get(st, "예정"),
                              "win": (g.get("W_PIT_P_NM") or "").strip(), "lose": (g.get("L_PIT_P_NM") or "").strip(),
                              "save": (g.get("SV_PIT_P_NM") or "").strip()})
        except Exception as e:  # noqa: BLE001
            print("실패", d, repr(e)[:120])
        d += timedelta(days=1)
        time.sleep(0.25)
    print("포스트시즌", len(games), "경기")
    path = os.path.join(ROOT, "data", f"postseason-{year}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"games": games}, f, ensure_ascii=False, separators=(",", ":"))
    for g in games:
        if g["state"] == "종료":
            try:
                save_box(g["id"], g["sr"])
            except Exception as e:  # noqa: BLE001
                print("상세 실패", g["id"], repr(e)[:120])
            time.sleep(0.4)


if __name__ == "__main__":
    if sys.argv[1] == "box":
        print(json.dumps(box(sys.argv[2], sys.argv[3]), ensure_ascii=False)[:3000])
    elif sys.argv[1] == "post":
        postseason(int(sys.argv[2]))
