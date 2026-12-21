#!/usr/bin/env python3
"""KBO 공식 선수 검색에서 10개 구단 등록 선수 전체를 가져와 data/rosters.json 으로 저장한다. 주 1회."""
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
OUT = os.path.join(ROOT, "data", "rosters.json")
URL = "https://www.koreabaseball.com/Player/Search.aspx"
P = "ctl00$ctl00$ctl00$cphContents$cphContents$cphContents$"
TEAMS = {"kt": "KT", "ss": "SS", "kia": "HT", "lg": "LG", "ds": "OB",
         "ssg": "SK", "lt": "LT", "nc": "NC", "hh": "HH", "kw": "WO"}
SCHOOL = re.compile(r"(초|중|고|대|중학교|고등학교|대학교|대학|리틀\)?|\(고\)|\(대\))$")
PRO = re.compile(r"(KIA|KT|LG|NC|SSG|SK|삼성|두산|롯데|한화|키움|넥센|히어로즈|상무|경찰|현대|태평양|해태|쌍방울|MBC|OB|빙그레|청보|삼미)")


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


class Client:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def req(self, data=None):
        h = {"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)", "Referer": URL}
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        r = urllib.request.Request(URL, data=body, headers=h)
        return self.op.open(r, timeout=30).read().decode("utf-8", "replace")


def form(s):
    d = dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', s))
    return {k: html.unescape(v) for k, v in d.items()}


def rows(s):
    out = []
    for m in re.finditer(r"<tr>(.*?)</tr>", s, re.S):
        t = m.group(1)
        pid = re.search(r"playerId=(\d+)", t)
        if not pid:
            continue
        tds = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", t, re.S)]
        if len(tds) < 7:
            continue
        hw = re.findall(r"\d+", tds[5])
        r = {"pid": pid.group(1), "no": tds[0], "n": tds[1], "pos": tds[3], "birth": tds[4],
             "career": tds[6], "link": "https://www.koreabaseball.com/Record/Player/" + ("PitcherDetail" if tds[3] == "투수" else "HitterDetail") + "/Basic.aspx?playerId=" + pid.group(1)}
        if len(hw) >= 2:
            r["h"], r["w"] = int(hw[0]), int(hw[1])
        parts = [p for p in r["career"].split("-") if p]
        last = -1
        for i, p in enumerate(parts):
            core = p.strip("()")
            if SCHOOL.search(core) and not PRO.search(core):
                last = i
        r["school"], r["teams"] = parts[: last + 1], parts[last + 1:]
        out.append(r)
    return out


def team(code):
    got = []
    for pos in ("1", "2", "3,4,5,6", "7,8,9"):
        seen = {r["pid"] for r in got}
        got += [r for r in team_pos(code, pos) if r["pid"] not in seen]
        time.sleep(0.4)
    print(f"{code}: 총 {len(got)}명")
    return got


def team_pos(code, pos):
    c = Client()
    s = c.req()
    d = form(s)
    d.update({"__EVENTTARGET": P + "ddlTeam", "__EVENTARGUMENT": "", P + "ddlTeam": code,
              P + "ddlPosition": "", P + "txtSearchPlayerName": ""})
    s = c.req(d)
    d = form(s)
    d.update({"__EVENTTARGET": P + "ddlPosition", "__EVENTARGUMENT": "", P + "ddlTeam": code,
              P + "ddlPosition": pos, P + "txtSearchPlayerName": ""})
    s = c.req(d)
    total = re.search(r"검색결과\s*:\s*(\d+)", txt(s))
    total = int(total.group(1)) if total else 0
    got = rows(s)
    page = 1
    while len(got) < total and page < 15:
        page += 1
        d = form(s)
        d.update({"__EVENTTARGET": P + f"ucPager$btnNo{page}", "__EVENTARGUMENT": "",
                  P + "ddlTeam": code, P + "ddlPosition": pos, P + "txtSearchPlayerName": "",
                  P + "hfPage": str(page)})
        s = c.req(d)
        new = [r for r in rows(s) if r["pid"] not in {x["pid"] for x in got}]
        if not new:
            print(f"  {code} {page}쪽에서 새 선수 없음 — 중단")
            break
        got += new
        time.sleep(0.4)
    print(f"  {code} {pos}: {len(got)} / {total}명")
    return got


def main():
    only = sys.argv[1:]
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {"teams": {}}
    teams = dict(old.get("teams", {}))
    for k, code in TEAMS.items():
        if only and k not in only:
            continue
        try:
            r = team(code)
            if len(r) >= 20:
                teams[k] = r
        except Exception as e:  # noqa: BLE001
            print("실패", code, repr(e)[:200])
        time.sleep(0.5)
    if only:
        for k in only:
            print(json.dumps(teams.get(k, [])[:3], ensure_ascii=False))
        return
    if teams == old.get("teams"):
        print("변경 없음")
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"teams": teams, "updated": time.strftime("%Y-%m-%d")}, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
