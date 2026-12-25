#!/usr/bin/env python3
"""지난 시즌 요약(최종 순위 · 부문별 1~4위)을 data/season-YYYY.json 으로 저장.

  python3 scripts/fetch_season.py 2025

포스트시즌 경기는 fetch_games.py post YYYY 가 따로 저장함.
"""
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
P = "ctl00$ctl00$ctl00$cphContents$cphContents$cphContents$"
TEAM = {"KT": "kt", "삼성": "ss", "KIA": "kia", "LG": "lg", "두산": "ds", "SSG": "ssg", "SK": "ssg",
        "롯데": "lt", "NC": "nc", "한화": "hh", "키움": "kw", "넥센": "kw"}
BAT = [("타율", "HRA_RT", "DESC"), ("홈런", "HR_CN", "DESC"), ("타점", "RBI_CN", "DESC"),
       ("안타", "HIT_CN", "DESC"), ("득점", "RUN_CN", "DESC")]
PIT = [("평균자책점", "ERA_RT", "ASC"), ("승리", "W_CN", "DESC"), ("탈삼진", "KK_CN", "DESC"),
       ("세이브", "SV_CN", "DESC"), ("홀드", "HOLD_CN", "DESC")]


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def form(s):
    d = dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', s))
    return {k: html.unescape(v) for k, v in d.items()}


class Page:
    def __init__(self, url):
        self.url = url
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.s = self.req()

    def req(self, data=None):
        h = {"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)", "Referer": self.url}
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        r = urllib.request.Request(self.url, data=body, headers=h)
        return self.op.open(r, timeout=30).read().decode("utf-8", "replace")

    def post(self, target, fields=None, **kw):
        fields = dict(fields or {}, **kw)
        d = form(self.s)
        for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', self.s, re.S):
            sel = re.search(r'<option[^>]*selected="selected"[^>]*value="([^"]*)"', m.group(2)) or \
                  re.search(r'<option[^>]*value="([^"]*)"[^>]*selected', m.group(2)) or \
                  re.search(r'<option[^>]*value="([^"]*)"', m.group(2))
            if sel:
                d[m.group(1)] = sel.group(1)
        d.update({P + k: v for k, v in fields.items()})
        d["__EVENTTARGET"], d["__EVENTARGUMENT"] = target, ""
        self.s = self.req(d)
        time.sleep(0.4)
        return self.s


def table_rows(s):
    m = re.search(r'<table[^>]*class="[^"]*tData[^"]*"[^>]*>(.*?)</table>', s, re.S)
    if not m:
        return []
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S):
        tds = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if tds:
            out.append(tds)
    return out


def standings(year):
    pg = Page("https://www.koreabaseball.com/Record/TeamRank/TeamRank.aspx")
    pg.post(P + "ddlYear", ddlYear=str(year), ddlSeries="0")
    out = []
    for r in table_rows(pg.s):
        if len(r) < 8 or not r[0].isdigit() or r[1] not in TEAM:
            continue
        out.append({"rank": int(r[0]), "team": TEAM[r[1]], "g": int(r[2]), "w": int(r[3]), "l": int(r[4]),
                    "d": int(r[5]), "pct": r[6], "gb": r[7]})
    return out if len(out) == 10 else []


def leaders(year, url, cats):
    pg = Page(url)
    pg.post(P + "ddlSeason$ddlSeason", {"ddlSeason$ddlSeason": str(year), "ddlSeries$ddlSeries": "0"})
    got = re.findall(r'<option selected="selected" value="(\d{4})"', pg.s)
    print("시즌 선택", got[:1])
    if str(year) not in got:
        raise SystemExit(f"{year} 시즌으로 바꾸지 못함")
    m = re.search(r"function sort\(colName\).*?__doPostBack\('([^']+)'", pg.s, re.S)
    target = m.group(1) if m else P + "btnSort"
    out = {}
    for name, col, order in cats:
        pg.post(target, hfOrderByCol=col, hfOrderBy=order, hfPage="1")
        rows = table_rows(pg.s)
        head = re.search(r"<thead>(.*?)</thead>", pg.s, re.S)
        ths = [txt(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", head.group(1), re.S)] if head else []
        key = {"HRA_RT": "AVG", "HR_CN": "HR", "RBI_CN": "RBI", "HIT_CN": "H", "RUN_CN": "R", "ERA_RT": "ERA",
               "W_CN": "W", "KK_CN": "SO", "SV_CN": "SV", "HOLD_CN": "HLD"}[col]
        ci = ths.index(key) if key in ths else None
        top = []
        for r in rows:
            if ci is None or len(r) <= ci or r[2] not in TEAM:
                continue
            top.append({"r": int(r[0]) if r[0].isdigit() else len(top) + 1, "n": r[1], "t": TEAM[r[2]], "v": r[ci]})
            if len(top) >= 4:
                break
        print(name, top)
        if top:
            out[name] = top
    return out


def main(year):
    st = standings(year)
    print("순위", [(x["rank"], x["team"], x["w"], x["l"]) for x in st])
    bat = leaders(year, "https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx", BAT)
    pit = leaders(year, "https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic1.aspx", PIT)
    if not st:
        print("순위를 못 가져와서 저장하지 않음")
        return
    path = os.path.join(ROOT, "data", f"season-{year}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"year": year, "standings": st, "leaders": {"bat": bat, "pit": pit},
                   "updated": time.strftime("%Y-%m-%d")}, f, ensure_ascii=False, separators=(",", ":"))
    print("저장", path)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2025)
