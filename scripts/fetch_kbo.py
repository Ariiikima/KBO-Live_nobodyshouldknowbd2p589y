#!/usr/bin/env python3
"""KBO 경기 결과·순위를 가져와 data/live.json 으로 저장한다.

GitHub Actions 에서 몇 분마다 실행된다. 내용이 바뀌었을 때만 파일을 고친다.
1순위: KBO 공식 사이트(koreabaseball.com), 실패하면 네이버 스포츠.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

KST = timezone(timedelta(hours=9))
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "live.json")
UA = "Mozilla/5.0 (KBO-Live personal fan page; +https://github.com)"

# 페이지에서 쓰는 팀 코드
TEAM = {
    "KT": "kt", "삼성": "ss", "KIA": "kia", "LG": "lg", "두산": "ds",
    "SSG": "ssg", "롯데": "lt", "NC": "nc", "한화": "hh", "키움": "kw",
    # KBO 내부 팀 ID
    "SS": "ss", "HT": "kia", "OB": "ds", "SK": "ssg", "LT": "lt",
    "HH": "hh", "WO": "kw",
}


def team(x):
    if not x:
        return None
    x = str(x).strip()
    if x in TEAM:
        return TEAM[x]
    for k, v in TEAM.items():
        if x.upper().startswith(k.upper()) or k in x:
            return v
    return None


def http(url, data=None, headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ---------------- KBO 공식 ----------------
def kbo_games(day):
    raw = http(
        "https://www.koreabaseball.com/ws/Main.asmx/GetKboGameList",
        {"leId": "1", "srId": "0,1,3,4,5,6,7,8,9", "date": day.strftime("%Y%m%d")},
        {"Referer": "https://www.koreabaseball.com/Schedule/Schedule.aspx",
         "X-Requested-With": "XMLHttpRequest"},
    )
    j = json.loads(raw)
    games = []
    for g in j.get("game") or []:
        a = team(g.get("AWAY_ID")) or team(g.get("AWAY_NM"))
        h = team(g.get("HOME_ID")) or team(g.get("HOME_NM"))
        if not a or not h:
            continue
        st = str(g.get("GAME_STATE_SC") or "")
        cancel = str(g.get("CANCEL_SC_ID") or "0") not in ("0", "")
        state = "취소" if cancel or st == "4" else {"1": "예정", "2": "진행", "3": "종료"}.get(st, "예정")
        inn = num(g.get("GAME_INN_NO"))
        tb = g.get("GAME_TB_SC")
        games.append({
            "id": g.get("G_ID") or f"{day:%Y%m%d}{a}{h}",
            "sr": g.get("SR_ID"),
            "date": day.strftime("%Y-%m-%d"),
            "time": (g.get("G_TM") or "")[:5],
            "away": a, "home": h,
            "as": num(g.get("T_SCORE_CN")), "hs": num(g.get("B_SCORE_CN")),
            "state": state,
            "inning": f"{inn}회{'초' if tb == 'T' else '말' if tb == 'B' else ''}" if state == "진행" and inn else "",
            "note": g.get("CANCEL_SC_NM") if cancel else "",
            "spA": (g.get("T_PIT_P_NM") or "").strip(), "spH": (g.get("B_PIT_P_NM") or "").strip(),
            "tv": g.get("TV_IF") or "", "lineup": bool(g.get("LINEUP_CK")),
            "park": g.get("S_NM") or "",
        })
    return games


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.inside = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table" and "tData" in (dict(attrs).get("class") or ""):
            self.inside += 1
        elif self.inside and tag == "tr":
            self.row = []
        elif self.inside and tag in ("td", "th") and self.row is not None:
            self.cell = ""

    def handle_endtag(self, tag):
        if tag == "table" and self.inside:
            self.inside -= 1
        elif self.inside and tag in ("td", "th") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif self.inside and tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, d):
        if self.cell is not None:
            self.cell += d


def kbo_standings():
    p = Table()
    p.feed(http("https://www.koreabaseball.com/Record/TeamRank/TeamRankDaily.aspx"))
    out = []
    for r in p.rows:
        # 순위, 팀명, 경기, 승, 패, 무, 승률, 게임차, 최근10경기, 연속, 홈, 방문
        if len(r) < 8 or not r[0].isdigit():
            continue
        k = team(r[1])
        if not k:
            continue
        out.append({"rank": num(r[0]), "team": k, "g": num(r[2]), "w": num(r[3]), "l": num(r[4]), "d": num(r[5]),
                    "gb": r[7], "last10": r[8] if len(r) > 8 else "", "streak": r[9] if len(r) > 9 else ""})
    out.sort(key=lambda x: (x["rank"] or 99, -(x["w"] or 0) / max(1, (x["w"] or 0) + (x["l"] or 0))))
    return out if len(out) == 10 else []


# ---------------- 네이버 (예비) ----------------
def naver_games(day):
    d = day.strftime("%Y-%m-%d")
    raw = http(
        "https://api-gw.sports.naver.com/schedule/games?fields=basic,baseball&upperCategoryId=kbaseball"
        f"&categoryId=kbo&fromDate={d}&toDate={d}&size=50",
        headers={"Referer": "https://m.sports.naver.com/", "Origin": "https://m.sports.naver.com"},
    )
    games = []
    for g in (json.loads(raw).get("result") or {}).get("games") or []:
        a, h = team(g.get("awayTeamName")), team(g.get("homeTeamName"))
        if not a or not h:
            continue
        sc = g.get("statusCode")
        state = "취소" if g.get("cancel") else {"BEFORE": "예정", "STARTED": "진행", "RESULT": "종료"}.get(sc, "예정")
        games.append({
            "id": g.get("gameId"), "date": d, "time": (g.get("gameDateTime") or "")[11:16],
            "away": a, "home": h, "as": g.get("awayTeamScore"), "hs": g.get("homeTeamScore"),
            "state": state, "inning": g.get("statusInfo") if state == "진행" else "",
            "note": "", "park": g.get("stadium") or "",
        })
    return games


def lineup(gid, sr):
    """발표된 선발 라인업. KBO 게임센터와 같은 자료."""
    req = urllib.request.Request(
        "https://www.koreabaseball.com/ws/Schedule.asmx/GetLineUpAnalysis",
        data=urllib.parse.urlencode({"leId": "1", "srId": sr, "seasonId": gid[:4], "gameId": gid}).encode(),
        headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest",
                 "Referer": "https://www.koreabaseball.com/Schedule/GameCenter/Main.aspx"})
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read().decode("utf-8", "replace"))

    def rows(v):
        t = json.loads(v[0]) if isinstance(v, list) and v and isinstance(v[0], str) else {}
        out = []
        for x in t.get("rows", []):
            c = [re.sub(r"<[^>]+>", "", str(y.get("Text") or "")).strip() for y in x.get("row", [])]
            if len(c) >= 3 and c[2]:
                out.append([c[0], c[1], c[2]])
        return out
    # [1] 홈팀 정보, [2] 원정팀 정보, [3] 홈 라인업, [4] 원정 라인업
    return {"home": rows(j[3]) if len(j) > 3 else [], "away": rows(j[4]) if len(j) > 4 else []}


def upcoming(now, today_games, log):
    """오늘 남은 경기 + 앞으로 6일 동안의 예정 경기 (선발 예고, 라인업 포함)."""
    out = [dict(g) for g in today_games if g["state"] == "예정"]
    for i in range(1, 7):
        d = now + timedelta(days=i)
        try:
            out += [g for g in kbo_games(d) if g["state"] == "예정"]
        except Exception as e:  # noqa: BLE001
            log.append(f"예정 {d:%m-%d} 실패: {e!r}"[:200])
        if len(out) >= 15:
            break
    for g in out:
        if g.pop("lineup", False) and g["date"] == now.strftime("%Y-%m-%d") and g.get("sr") is not None:
            try:
                g["lu"] = lineup(g["id"], g["sr"])
            except Exception as e:  # noqa: BLE001
                log.append(f"라인업 실패 {g['id']}: {e!r}"[:200])
    return out[:15]


def games_for(day, log):
    for name, fn in (("kbo", kbo_games), ("naver", naver_games)):
        try:
            g = fn(day)
            log.append(f"{name} {day:%Y-%m-%d}: {len(g)}경기")
            return g, name
        except Exception as e:  # noqa: BLE001
            log.append(f"{name} {day:%Y-%m-%d} 실패: {e!r}"[:300])
    return None, None


def main():
    now = datetime.now(KST)
    if len(sys.argv) > 1:  # 테스트: python fetch_kbo.py 20250920
        day = datetime.strptime(sys.argv[1], "%Y%m%d").replace(tzinfo=KST)
        log = []
        g, src = games_for(day, log)
        print("\n".join(log))
        print(json.dumps(g, ensure_ascii=False, indent=1)[:3000])
        try:
            print("순위:", json.dumps(kbo_standings(), ensure_ascii=False)[:1500])
        except Exception as e:  # noqa: BLE001
            print("순위 실패:", repr(e))
        return

    log = []
    today, src = games_for(now, log)
    games, gday = today or [], now
    if today is not None and not today:
        # 오늘 경기가 없으면 최근 7일 안의 마지막 경기일
        for i in range(1, 8):
            d = now - timedelta(days=i)
            g, s = games_for(d, log)
            if g:
                games, gday = g, d
                break
    try:
        nxt = upcoming(now, today or [], log)
    except Exception as e:  # noqa: BLE001
        nxt = []
        log.append(f"예정 경기 실패: {e!r}"[:200])
    for g in games:
        g.pop("lineup", None)
    try:
        standings = kbo_standings()
    except Exception as e:  # noqa: BLE001
        standings = []
        log.append(f"순위 실패: {e!r}"[:300])
    print("\n".join(log))

    # 진행 중이거나 끝난 경기는 상세 기록(박스스코어)도 저장
    try:
        from fetch_games import save_box
        for g in games:
            if g.get("sr") is not None and g["state"] in ("진행", "종료"):
                try:
                    if save_box(g["id"], g["sr"]):
                        print("상세 기록 갱신", g["id"])
                except Exception as e:  # noqa: BLE001
                    print("상세 실패", g["id"], repr(e)[:120])
    except ImportError:
        pass

    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    if today is None and not standings and old:
        print("가져오기 실패 — 기존 파일 유지")
        return
    new = {
        "season": now.year if now.month >= 3 else now.year - 1,
        "gameDay": gday.strftime("%Y-%m-%d") if games else "",
        "isToday": bool(games) and gday.date() == now.date(),
        "games": games,
        "upcoming": nxt,
        "standings": standings,
        "source": src or "",
    }
    # 시즌별 순위도 따로 보관 (연도 선택 화면용)
    if standings and len(standings) == 10:
        sp = os.path.join(os.path.dirname(OUT), f"standings-{new['season']}.json")
        try:
            prev = json.load(open(sp, encoding="utf-8")).get("standings")
        except Exception:  # noqa: BLE001
            prev = None
        if prev != standings:
            with open(sp, "w", encoding="utf-8") as f:
                json.dump({"season": new["season"], "standings": standings,
                           "updated": now.strftime("%Y-%m-%dT%H:%M:%S+09:00")}, f, ensure_ascii=False, separators=(",", ":"))
    body = {k: v for k, v in old.items() if k != "updated"}
    if body == new:
        print("변경 없음")
        return
    new["updated"] = now.strftime("%Y-%m-%dT%H:%M:%S+09:00")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
    print("live.json 갱신")


if __name__ == "__main__":
    main()
