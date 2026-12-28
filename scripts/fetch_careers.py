#!/usr/bin/env python3
"""선수별 연도별 기록(어느 팀에서 뛰었는지)·이번 시즌 기록·최근 10경기·순위 기록을 KBO에서 모아
data/careers/<팀>.json 으로 저장 (선수 페이지의 '통계'·'경력' 탭에서 씀).

  python3 scripts/fetch_careers.py          # 전체 등록 선수
  python3 scripts/fetch_careers.py ssg 5    # 테스트: SSG 5명만
"""
import html
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "data", "careers")
UA = {"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)"}
BAT_Y = ["연도", "팀명", "AVG", "G", "PA", "AB", "R", "H", "2B", "3B", "HR", "RBI", "SB", "BB", "SO", "SLG", "OBP"]
PIT_Y = ["연도", "팀명", "ERA", "G", "W", "L", "SV", "HLD", "IP", "H", "HR", "BB", "SO", "R", "ER"]


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def get(url):
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25).read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            time.sleep(2 + i * 3)
    return ""


def tables(s):
    out = []
    for t in re.findall(r"<table[^>]*>(.*?)</table>", s, re.S):
        thead = re.search(r"<thead>(.*?)</thead>", t, re.S)
        th = [txt(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", thead.group(1) if thead else t, re.S)]
        body = re.search(r"<tbody>(.*?)</tbody>", t, re.S)
        rows = [[txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body.group(1) if body else t, re.S)]
        foot = re.search(r"<tfoot>(.*?)</tfoot>", t, re.S)
        tot = [txt(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", foot.group(1), re.S)] if foot else []
        out.append((th, [r for r in rows if r and r[0] != "기록이 없습니다."], tot))
    return out


def pick(th, row, cols):
    d = dict(zip(th, row))
    return [d.get(c, "") for c in cols]


def player(link):
    pit = "PitcherDetail" in link
    total = link.replace("Basic.aspx", "Total.aspx")
    res = {"t": "pit" if pit else "bat"}
    cols = PIT_Y if pit else BAT_Y
    tt = tables(get(total))
    if tt:
        th, rows, tot = tt[0]
        res["yrs"] = [pick(th, r, cols) for r in rows if r and re.match(r"^\d{4}$", r[0])]
        if tot and tot[0] == "통산":
            res["tot"] = pick(th, ["통산", ""] + tot[1:], cols)[2:]
    time.sleep(0.25)
    bt = tables(get(link))
    if len(bt) >= 2 and bt[0][1]:
        season = dict(zip(bt[0][0], bt[0][1][0]))
        if bt[1][1]:
            season.update(dict(zip(bt[1][0], bt[1][1][0])))
        res["season"] = season
    for th, rows, _ in bt[2:]:
        if th[:3] == ["일자", "구분", "상대"]:
            res["recent"] = [r[:len(th)] for r in rows[:10]]
            res["recentH"] = th[:len(rows[0])] if rows else th
        elif th[:4] == ["연도", "항목", "기록", "순위"]:
            res["ranks"] = rows[:15]
    time.sleep(0.25)
    return res


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    lim = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    ro = json.load(open(os.path.join(ROOT, "data", "rosters.json"), encoding="utf-8"))["teams"]
    os.makedirs(OUT, exist_ok=True)
    for team, lst in ro.items():
        if only and team != only:
            continue
        path = os.path.join(OUT, f"{team}.json")
        try:
            old = json.load(open(path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = {}
        out, n = {}, 0
        for p in lst:
            if lim and n >= lim:
                break
            if not p.get("link"):
                continue
            n += 1
            try:
                r = player(p["link"])
            except Exception as e:  # noqa: BLE001
                print("실패", team, p["n"], e)
                r = old.get(p["pid"])
            if r and (r.get("yrs") or r.get("season")):
                out[p["pid"]] = r
        if out and out != old:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        print(team, "선수", n, "명 · 기록 있음", len(out), "명")
        if lim:
            k = next(iter(out), None)
            if k:
                print(json.dumps(out[k], ensure_ascii=False)[:900])


if __name__ == "__main__":
    main()
