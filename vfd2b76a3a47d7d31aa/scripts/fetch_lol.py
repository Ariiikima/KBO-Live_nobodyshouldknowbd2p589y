#!/usr/bin/env python3
"""LoL Esports에서 LCK·MSI·롤드컵·퍼스트 스탠드 일정·점수·순위·세트 기록·선수단을 받아 data/ 에 저장한다.

  python3 scripts/fetch_lol.py          일정·점수·순위·세트 기록·개인 기록
  python3 scripts/fetch_lol.py rosters  선수단 (하루 한 번)

lolesports.com 화면이 쓰는 주소를 그대로 읽는다(비공식). 실패하면 기존 파일을 건드리지 않는다.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

DATA = os.environ.get("LOL_DATA") or os.path.join(os.path.dirname(__file__), "..", "data")
KST = timezone(timedelta(hours=9))
API = "https://esports-api.lolesports.com/persisted/gw/"
FEED = "https://feed.lolesports.com/livestats/v1/window/"
KEY = os.environ.get("LOLESPORTS_KEY") or "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"  # lolesports.com 화면이 쓰는 공개 키
LCK = "98767991310872058"
# 대회(앱의 카테고리) ← lolesports 리그 이름. LCK컵은 LCK 리그 안에서 날짜로 나눔
SLUGS = {"lck": ("lck", LCK), "msi": ("msi", "98767991325878492"), "worlds": ("wor", "98767975604431411"),
         "first_stand": ("fst", "113464388705111224"),
         "ewc_lol": ("ewc", "116838530616006090"), "kespa_cup": ("kespa", "116929044967296666")}
CODES = {"GEN": "gen", "HLE": "hle", "T1": "t1", "DK": "dk", "KT": "kt", "BRO": "bro", "HJB": "bro", "HBRO": "bro",
         "NS": "ns", "BFX": "bfx", "FOX": "bfx", "KRX": "krx", "DRX": "krx", "DNS": "dns", "DNF": "dns"}
NAMES = [("gen.g", "gen"), ("hanwha", "hle"), ("dplus", "dk"), ("rolster", "kt"), ("brion", "bro"), ("nongshim", "ns"),
         ("fearx", "bfx"), ("drx", "krx"), ("soopers", "dns"), ("dn ", "dns")]
ROLE = {"top": "탑", "jungle": "정글", "mid": "미드", "bottom": "원딜", "support": "서포터"}
BLOCK = {"Finals": "결승", "Playoffs": "플레이오프", "Play-In": "플레이-인", "Play-Ins": "플레이-인"}


def get(url, key=True, tries=3):
    h = {"User-Agent": "Mozilla/5.0 (LCK Live personal fan page)"}
    if key:
        h["x-api-key"] = KEY
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25) as r:
                b = r.read()
                return json.loads(b) if b else None
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            if i == tries - 1:
                raise
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
        time.sleep(2 * (i + 1))


def api(name, **q):
    q["hl"] = q.get("hl", "ko-KR")
    return (get(API + name + "?" + urllib.parse.urlencode(q)) or {}).get("data") or {}


def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def save(name, obj, ignore=()):
    """내용이 바뀌었을 때만 저장."""
    old = load(name, None)
    strip = lambda o: {k: v for k, v in o.items() if k not in ignore} if isinstance(o, dict) else o  # noqa: E731
    if old is not None and strip(old) == strip(obj):
        return False
    path = os.path.join(DATA, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    print("저장", name)
    return True


def team(t):
    c = CODES.get((t.get("code") or "").upper())
    if c:
        return c
    n = (t.get("name") or "").lower()
    return next((v for k, v in NAMES if k in n), "")


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


FOREIGN = {"FURIA": "fur", "FUR": "fur", "LLL": "loud", "TLAW": "tl", "TL": "tl"}
TEAM = {}  # 해외 팀 이름


def anyteam(t):
    """LCK 팀이 아니면 영문 약칭을 그대로 씀. 상대 미정이면 빈 값."""
    k = team(t)
    c = (t.get("code") or "").upper()
    if k or not c or c == "TBD":
        return k
    k = FOREIGN.get(c, re.sub(r"[^a-z0-9]", "", c.lower()))
    TEAM[k] = {"n": t.get("name") or c, "s": c}
    return k


def all_games(year):
    ids = {s: i for s, (_, i) in SLUGS.items()}
    try:
        for lg in api("getLeagues").get("leagues") or []:
            if lg.get("slug") in ids:
                ids[lg["slug"]] = lg["id"]
    except Exception as e:  # noqa: BLE001
        print("리그 목록 실패", repr(e)[:100])
    try:
        ts = tournaments()
    except Exception:  # noqa: BLE001
        ts = []

    def comp(slug, d):
        if slug != "lck":
            return SLUGS[slug][0]
        t = next((t for t in ts if t["startDate"] <= d <= t.get("endDate", "")), None)
        return "cup" if (stage_name(t) == "LCK컵" if t else d < f"{year}-03-15") else "lck"
    out = []
    for slug in SLUGS:
        try:
            out += [{**g, "comp": comp(slug, g["date"])} for g in schedule(year, ids[slug], team if slug == "lck" else anyteam)]
        except Exception as e:  # noqa: BLE001
            if slug == "lck":
                raise
            print("일정 실패", slug, repr(e)[:100])
    return sorted(out, key=lambda g: (g["date"], g["time"], g["id"]))


def schedule(year, league, team):
    """한 리그의 그 해 경기 전부."""
    ev, seen, q = {}, set(), [None]
    while q and len(seen) < 25:
        tok = q.pop()
        if tok in seen:
            continue
        seen.add(tok)
        s = api("getSchedule", leagueId=league, **({"pageToken": tok} if tok else {})).get("schedule") or {}
        evs = [e for e in s.get("events") or [] if e.get("startTime")]
        for e in evs:
            if e.get("type") == "match" and e.get("match"):
                ev[e["match"]["id"]] = e
        pg = s.get("pages") or {}
        if pg.get("newer"):
            q.append(pg["newer"])
        if pg.get("older") and evs and min(when(e["startTime"]) for e in evs).astimezone(KST).year >= year:
            q.append(pg["older"])
    out = []
    for mid, e in ev.items():
        d = when(e["startTime"]).astimezone(KST)
        ts = e["match"].get("teams") or []
        if d.year != year or len(ts) != 2:
            continue
        a, h = team(ts[0]), team(ts[1])
        if not a or not h:
            continue  # 아직 상대가 정해지지 않은 경기
        wins = [((t.get("result") or {}).get("gameWins") or 0) for t in ts]
        st = {"unstarted": "예정", "inProgress": "진행", "completed": "종료"}.get(e.get("state"), "예정")
        block = e.get("blockName") or ""
        out.append({"id": mid, "date": d.strftime("%Y-%m-%d"), "time": d.strftime("%H:%M"), "away": a, "home": h,
                    "state": st, "as": wins[0], "hs": wins[1], "bo": ((e["match"].get("strategy") or {}).get("count") or 0),
                    "block": BLOCK.get(block, block)})
    return sorted(out, key=lambda g: (g["date"], g["time"], g["id"]))


def tournaments():
    ts = ((api("getTournamentsForLeague", leagueId=LCK).get("leagues") or [{}])[0].get("tournaments")) or []
    return sorted((t for t in ts if t.get("startDate")), key=lambda t: t["startDate"])


def tournament(today):
    return next((t for t in reversed(tournaments()) if t["startDate"] <= today), None)


def stage_name(t):
    s = (t.get("slug") or "").lower()
    if "cup" in s or "split_1" in s:
        return "LCK컵"
    if "3-5" in s or "3-4" in s or "split_3" in s:
        return "LCK 후반기"
    if "1-2" in s or "split_2" in s:
        return "LCK 1~2라운드"
    return "LCK"


def standings(t, games):
    recs = {}
    for st in (api("getStandingsV3", tournamentId=t["id"]).get("standings") or []):
        for stage in st.get("stages") or []:
            cur = {}
            for sec in stage.get("sections") or []:
                for r in sec.get("rankings") or []:
                    for x in r.get("teams") or []:
                        k, rec = team(x), x.get("record") or {}
                        if k:
                            cur[k] = (rec.get("wins") or 0, rec.get("losses") or 0)
            if len(cur) == 10 and not recs:
                recs = cur
    if not recs:
        return []
    sd = defaultdict(int)
    for g in games:
        if g["state"] == "종료" and t["startDate"] <= g["date"] and g["bo"] <= 3:
            sd[g["away"]] += g["as"] - g["hs"]
            sd[g["home"]] += g["hs"] - g["as"]
    rows = sorted(recs.items(), key=lambda x: (-x[1][0], x[1][1], -sd[x[0]]))
    return [{"rank": i + 1, "team": k, "w": w, "l": l, "sd": sd[k]} for i, (k, (w, l)) in enumerate(rows)]


# ---------- 세트별 기록 ----------
def champs():
    old = load("champs.json", {})
    if old.get("m") and time.time() - old.get("at", 0) < 20 * 86400:
        return old["m"]
    try:
        v = get("https://ddragon.leagueoflegends.com/api/versions.json", key=False)[0]
        j = get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/ko_KR/champion.json", key=False)
        m = {k: x["name"] for k, x in j["data"].items()}
        save("champs.json", {"at": int(time.time()), "m": m})
        return m
    except Exception as e:  # noqa: BLE001
        print("챔피언 이름 실패", repr(e)[:100])
        return old.get("m") or {}


def iso10(t):
    t = t.astimezone(timezone.utc).replace(microsecond=0)
    return t.replace(second=t.second // 10 * 10).strftime("%Y-%m-%dT%H:%M:%SZ")


def last_frame(gid):
    """그 세트의 (메타, 첫 시각, 마지막 프레임)."""
    first = get(FEED + gid, key=False)
    if not first or not first.get("frames"):
        return None
    t0 = when(first["frames"][0]["rfc460Timestamp"])
    limit = datetime.now(timezone.utc) - timedelta(seconds=60)
    best = first["frames"][-1]
    for m in (180, 120, 90, 70, 60, 50, 40, 30, 20, 10):
        t = min(t0 + timedelta(minutes=m), limit)
        w = get(FEED + gid + "?" + urllib.parse.urlencode({"startingTime": iso10(t)}), key=False)
        if w and w.get("frames"):
            f = w["frames"][-1]
            if f["rfc460Timestamp"] > best["rfc460Timestamp"]:
                best = f
            break
    return first["gameMetadata"], t0, best


def side(meta, fr, cn):
    pl = []
    st = {p["participantId"]: p for p in fr.get("participants") or []}
    for p in meta.get("participantMetadata") or []:
        s, n = st.get(p["participantId"], {}), (p.get("summonerName") or "").strip()
        pl.append({"role": ROLE.get(p.get("role"), ""), "n": n.split(" ", 1)[1] if " " in n else n,
                   "ch": cn.get(p.get("championId"), p.get("championId") or ""), "k": s.get("kills", 0), "d": s.get("deaths", 0),
                   "a": s.get("assists", 0), "cs": s.get("creepScore", 0), "g": s.get("totalGold", 0)})
    return {"k": fr.get("totalKills", 0), "g": fr.get("totalGold", 0), "tw": fr.get("towers", 0), "pl": pl}


def box(g, cn):
    ev = (api("getEventDetails", id=g["id"]).get("event") or {}).get("match") or {}
    ids = {t["id"]: anyteam(t) for t in ev.get("teams") or []}
    sets, complete = [], True
    for gm in ev.get("games") or []:
        if gm.get("state") != "completed":
            continue
        s = {"n": gm["number"], "win": ""}
        try:
            r = last_frame(gm["id"])
        except Exception as e:  # noqa: BLE001
            print("세트 기록 실패", gm["id"], repr(e)[:80])
            r = None
        if r:
            meta, t0, fr = r
            blue = ids.get(next((t["id"] for t in gm.get("teams") or [] if t.get("side") == "blue"), ""), "")
            B, R = side(meta["blueTeamMetadata"], fr["blueTeam"], cn), side(meta["redTeamMetadata"], fr["redTeam"], cn)
            s["a"], s["h"] = (B, R) if blue == g["away"] else (R, B)
            sec = (when(fr["rfc460Timestamp"]) - t0).total_seconds()
            s["sec"], s["dur"] = int(sec), f"약 {round(sec / 60)}분"
            s["win"] = "away" if (s["a"]["tw"], s["a"]["g"]) > (s["h"]["tw"], s["h"]["g"]) else "home"
        else:
            complete = False
        sets.append(s)
    if g["as"] == 0 or g["hs"] == 0:
        for s in sets:
            s["win"] = "away" if g["as"] else "home"
    elif [sum(s["win"] == x for s in sets) for x in ("away", "home")] != [g["as"], g["hs"]]:
        for s in sets:  # 타워 수로 고른 승자가 실제 점수와 안 맞으면 표시하지 않음
            s["win"] = ""
    return {"id": g["id"], "date": g["date"], "bo": g["bo"], "ok": complete and len(sets) == g["as"] + g["hs"],
            "away": {"team": g["away"], "r": g["as"]}, "home": {"team": g["home"], "r": g["hs"]}, "sets": sets}


def boxes(games):
    cn, n = None, 0
    today = datetime.now(KST).date()
    for g in reversed([g for g in games if g["state"] == "종료"]):
        old = load(f"games/{g['id']}.json", None)
        fresh = (today - datetime.fromisoformat(g["date"]).date()).days <= 3
        if old and (old.get("ok") or not fresh):
            continue
        if n >= 12:  # 한 번에 너무 많이 요청하지 않도록
            break
        n += 1
        cn = cn or champs()
        try:
            save(f"games/{g['id']}.json", box(g, cn))
        except Exception as e:  # noqa: BLE001
            print("경기 기록 실패", g["id"], repr(e)[:100])


def leaders(games, year):
    out = {}
    for c, n in (("lck", "LCK"), ("cup", "LCK컵"), ("fst", "퍼스트 스탠드"), ("msi", "MSI"), ("wor", "롤드컵"), ("ewc", "EWC"), ("kespa", "KeSPA컵")):
        items = leader_items([g for g in games if g["comp"] == c])
        if items:
            out[c] = {"label": f"{year} {n}.", "items": items}
    if out:
        save("leaders.json", {"season": year, "comps": out})


def leader_items(games):
    P = defaultdict(lambda: defaultdict(float))
    for g in games:
        b = load(f"games/{g['id']}.json", None) if g["state"] == "종료" else None
        for s in (b or {}).get("sets", []):
            for sd, k in (("a", "away"), ("h", "home")):
                for p in (s.get(sd) or {}).get("pl", []):
                    x = P[(b[k]["team"], p["n"])]
                    x["n"] += 1
                    x["min"] += s.get("sec", 0) / 60
                    for f in ("k", "d", "a", "cs"):
                        x[f] += p[f]
    if not P:
        return None
    need = max(x["n"] for x in P.values()) * .4
    Q = {k: x for k, x in P.items() if x["n"] >= need}

    def top(fn, fmt, src):
        l, out = sorted(((fn(x), k, x) for k, x in src.items()), key=lambda v: -v[0])[:5], []
        for i, (v, (t, n), x) in enumerate(l):
            r = out[-1]["r"] if out and out[-1]["v"] == fmt(v) else i + 1
            out.append({"r": r, "n": n, "t": t, "v": fmt(v), "s": f"{int(x['n'])}세트"})
        return out
    whole = lambda v: str(int(v))  # noqa: E731
    return {
        "KDA": top(lambda x: (x["k"] + x["a"]) / max(1, x["d"]), "{:.2f}".format, Q),
        "킬": top(lambda x: x["k"], whole, P), "어시스트": top(lambda x: x["a"], whole, P),
        "분당 CS": top(lambda x: x["cs"] / x["min"] if x["min"] else 0, "{:.1f}".format, Q)}


def rosters():
    out = {}
    for t in api("getTeams").get("teams") or []:
        k = team(t)
        if not k or (t.get("homeLeague") or {}).get("name") != "LCK" or t.get("status") == "archived" or k in out:
            continue
        pl = [{"pid": p["id"], "n": (p.get("summonerName") or "").strip(), "pos": ROLE.get(p.get("role"), ""),
               "rn": " ".join(x for x in (p.get("lastName"), p.get("firstName")) if x)} for p in t.get("players") or []]
        if pl:
            out[k] = pl
    if len(out) >= 8:
        save("rosters.json", {"teams": out})
    else:
        print("선수단 팀 수가 모자라 저장하지 않음", len(out))


def main():
    now = datetime.now(KST)
    year = now.year + 1 if (now.month, now.day) >= (11, 20) else now.year  # 롤드컵이 끝난 뒤 다음 해로
    year = int(os.environ.get("LOL_YEAR") or year)  # 시험용
    today = now.strftime("%Y-%m-%d")
    games = all_games(year)
    print(year, "경기", len(games))
    if games:
        save(f"schedule-{year}.json", {"year": year, "teams": TEAM, "games": games})
    for g in games:
        if g["state"] == "진행":
            g["inning"] = f"{g['as'] + g['hs'] + 1}세트"
    show, nxt = [], []
    for c in sorted({g["comp"] for g in games}):
        l = [g for g in games if g["comp"] == c]
        done = [g["date"] for g in l if g["date"] < today and g["state"] != "예정"]
        day = today if any(g["date"] == today for g in l) else (done[-1] if done else "")
        show += [g for g in l if g["date"] == day]
        up = [g for g in l if g["state"] == "예정" and g["date"] >= today]
        days = sorted({g["date"] for g in up})[:2]
        nxt += [g for g in up if g["date"] in days]
    old = load("live.json", {})
    rank = old.get("standings") if isinstance(old.get("standings"), dict) else {}
    if old.get("season") != year:
        rank = {}
    try:
        t = tournament(today) if games and any(g["comp"] in ("lck", "cup") and g["state"] != "예정" for g in games) else None
        if t and t["startDate"][:4] == str(year):
            new = standings(t, [g for g in games if g["comp"] in ("lck", "cup")])
            if new:
                rank = {**rank, "cup" if stage_name(t) == "LCK컵" else "lck": {"stage": stage_name(t), "rows": new}}
    except Exception as e:  # noqa: BLE001
        print("순위 실패", repr(e)[:100])
    save("live.json", {"season": year, "teams": TEAM, "games": show,
                       "upcoming": nxt, "standings": rank,
                       "updated": now.isoformat(timespec="seconds")}, ignore=("updated",))
    boxes(games)
    leaders(games, year)


if __name__ == "__main__":
    try:
        rosters() if sys.argv[1:] == ["rosters"] else main()
    except Exception as e:  # noqa: BLE001
        print("::warning::LoL Esports 데이터를 받지 못했어요:", repr(e)[:200])
