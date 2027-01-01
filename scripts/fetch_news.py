#!/usr/bin/env python3
"""KBO 공식 홈페이지의 보도자료·뉴스 제목과 링크를 data/kbo-news.json 으로 저장한다 (기사 본문은 가져오지 않음)."""
import html
import json
import os
import re
import urllib.request

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "kbo-news.json")
BASE = "https://www.koreabaseball.com"


def get(u):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)"})
    return urllib.request.urlopen(r, timeout=25).read().decode("utf-8", "replace")


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def main():
    items = []
    try:
        s = get(BASE + "/MediaNews/Notice/List.aspx")
        for m in re.finditer(r'<td class="tit">\s*<a href="(/MediaNews/Notice/View\.aspx\?bdSe=\d+)">(.*?)</a>.*?<td>(\d{4}\.\d\d\.\d\d)</td>', s, re.S):
            items.append({"d": m.group(3).replace(".", "-"), "t": txt(m.group(2)), "u": BASE + m.group(1), "k": "보도자료"})
    except Exception as e:  # noqa: BLE001
        print("보도자료 실패", repr(e)[:120])
    try:
        s = get(BASE + "/MediaNews/News/BreakingNews/List.aspx")
        for m in re.finditer(r'<strong><a href="View\.aspx\?bdSe=(\d+)">(.*?)</a></strong>.*?class="date">(\d{4}\.\d\d\.\d\d)<', s, re.S):
            items.append({"d": m.group(3).replace(".", "-"), "t": txt(m.group(2)),
                          "u": BASE + "/MediaNews/News/BreakingNews/View.aspx?bdSe=" + m.group(1), "k": "뉴스"})
    except Exception as e:  # noqa: BLE001
        print("뉴스 실패", repr(e)[:120])
    if not items:
        return
    seen, out = set(), []
    import artdate
    start = artdate.season_start()  # 지난 시즌 소식은 빼기
    for it in sorted(items, key=lambda x: x["d"], reverse=True):
        if it["u"] in seen or it["d"] < start or artdate.old_topic(it["t"]):
            continue
        seen.add(it["u"])
        out.append(it)
    out = out[:25]
    try:
        old = json.load(open(OUT, encoding="utf-8")).get("items")
    except Exception:  # noqa: BLE001
        old = None
    print("KBO 소식", len(out), "건")
    if old == out:
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"items": out}, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
