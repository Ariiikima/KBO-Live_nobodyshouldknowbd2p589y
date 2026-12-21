#!/usr/bin/env python3
"""KBO 기록실 TOP5(타자 15개, 투수 15개 부문)를 data/leaders.json 으로 저장한다."""
import html
import json
import os
import re
import time
import urllib.request

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "leaders.json")
TEAM = {"KT": "kt", "삼성": "ss", "KIA": "kia", "LG": "lg", "두산": "ds", "SSG": "ssg",
        "롯데": "lt", "NC": "nc", "한화": "hh", "키움": "kw"}


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def main():
    req = urllib.request.Request("https://www.koreabaseball.com/Record/Ranking/Top5.aspx",
                                 headers={"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)"})
    s = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
    blocks = re.findall(r'class="title">\s*(.*?)\s*TOP5\s*</span>.*?<ol class="rankList">(.*?)</ol>', s, re.S)
    if not blocks:
        # 첫 부문은 제목 형식이 달라서 따로 잡음
        print("부문을 찾지 못함")
        return
    first = re.search(r'<ol class="rankList">(.*?)</ol>', s, re.S)
    lists = []
    if first and first.group(1) != blocks[0][1]:
        lists.append(("타율", first.group(1)))
    lists += [(txt(t), b) for t, b in blocks]
    out = {"bat": {}, "pit": {}}
    side = "bat"
    for title, b in lists:
        if title in ("평균자책점", "ERA") or (side == "bat" and title in out["bat"]):
            side = "pit"
        rows = []
        for li in re.findall(r"<li>(.*?)</li>", b, re.S):
            rk = re.search(r"rank(\d+)", li)
            n = re.search(r"class='rank\d+ name'>(.*?)</span>", li, re.S) or re.search(r'class="rank\d+ name">(.*?)</span>', li, re.S)
            tm = re.search(r'class="team">(.*?)</span>', li, re.S)
            v = re.search(r'class="rr">(.*?)</span>', li, re.S)
            if n and tm and v:
                rows.append({"r": int(rk.group(1)) if rk else len(rows) + 1, "n": txt(n.group(1)),
                             "t": TEAM.get(txt(tm.group(1)), ""), "v": txt(v.group(1))})
        if rows:
            out[side][title] = rows
    print("타자", list(out["bat"]), "\n투수", list(out["pit"]))
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    if {k: old.get(k) for k in ("bat", "pit")} == out:
        print("변경 없음")
        return
    out["updated"] = time.strftime("%Y-%m-%d")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
