#!/usr/bin/env python3
"""LCK 기사 제목·날짜·링크를 모아 저장한다 (본문은 가져오지 않음).
  data/stove-news.json    이적·계약 소식    data/stove-archive.json  선수 프로필용 보관함
  data/lck-news.json      그 밖의 LCK 소식"""
import html
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

DATA = os.environ.get("LOL_DATA") or os.path.join(os.path.dirname(__file__), "..", "data")
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
SEASON = NOW.year + 1 if (NOW.month, NOW.day) >= (11, 20) else NOW.year  # 지금 시즌 (롤드컵이 끝나면 다음 해)
KEEP_DAYS = 14  # 이보다 오래된 기사는 쓰지 않음
MOVE_Q = ["LCK 영입", "LCK 재계약", "LCK 로스터 발표", "LCK 감독 선임"]
LCK_Q = ["LCK 경기 결과", "LCK 승리", "LoL MSI", "롤드컵", "롤 퍼스트 스탠드", "롤 EWC", "롤 KeSPA컵", "LCK 일정 개막", "롤 e스포츠 LCK"]
LOL = re.compile(r"LCK|롤드컵|LoL|리그 오브 레전드|월즈|MSI|T1|티원|젠지|한화생명|디플러스|롤스터|브리온|농심|피어엑스|DRX|수퍼스")
MOVE = re.compile(r"계약|영입|잔류|이적|선임|결별|합류|복귀|입단|로스터")
SKIP = re.compile(r" vs .*\d[–-]\d|SK텔레콤|SKT|\bSK\b|다이어 울브즈|롤드컵 선발전|이관형|만평|LoL Esports \||\?|유력|임박|설\b|전망|분석|칼럼|사설|기자수첩|포토|퀴즈|루머|소문|배당|토토|발로란트|VCT|배그|PUBG|야구|축구|농구|배구|챌린저스|CL\b")


def load(name):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f).get("items") or []
    except Exception:  # noqa: BLE001
        return []


def save(name, items):
    if items is not None and items != load(name):
        with open(os.path.join(DATA, name), "w", encoding="utf-8") as f:
            json.dump({"items": items}, f, ensure_ascii=False, separators=(",", ":"))
        print("저장", name, len(items))


def fetch(q):
    u = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q + " when:14d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    s = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read().decode("utf-8", "replace")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", s, re.S):
        g = [re.search(rf"<{t}>(.*?)</{t}>", it, re.S) for t in ("title", "link", "pubDate")]
        if not all(g):
            continue
        t = re.sub(r"\s+-\s+[^-]+$", "", html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", g[0].group(1))).strip())
        try:
            w = parsedate_to_datetime(g[2].group(1)).astimezone(KST)
        except Exception:  # noqa: BLE001
            continue
        out.append({"d": w.strftime("%Y-%m-%d"), "ts": w.isoformat(), "t": t, "u": html.unescape(g[1].group(1).strip())})
    return out


def old_topic(t):
    """제목이 지난 해 이야기인지 (2022 롤드컵, 2026 시즌 결산 …)"""
    ys = [int(y) for y in re.findall(r"(?<!\d)(20[12]\d)(?!\d)", t)] + [2000 + int(y) for y in re.findall(r"(?<!\d)['’‘](\d{2})(?!\d)", t)]
    return bool(ys) and max(ys) < SEASON


def words(t):
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t) if w not in ("LCK", "LoL", "영입", "계약", "재계약", "공식", "오피셜")}


def same(a, b):
    x, y = words(a["t"]), words(b["t"])
    near = abs((datetime.fromisoformat(a["d"]) - datetime.fromisoformat(b["d"])).days) <= 3
    return near and bool(x and y) and len(x & y) / min(len(x), len(y)) >= .5


def collect(qs, ok, n):
    items = []
    for q in qs:
        try:
            items += fetch(q)
        except Exception as e:  # noqa: BLE001
            print("실패", q, repr(e)[:100])
    if not items:
        return None  # 구글 뉴스가 안 되면 지난 목록을 그대로 둠
    import artdate  # 기사 페이지에 적힌 진짜 작성일
    import gnews  # 구글 뉴스 링크 → 실제 기사 주소 (휴대폰 앱에서 바로 기사로 열리게)
    first = (NOW - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    out, tried = [], set()
    for x in sorted(items, key=lambda x: x["ts"], reverse=True):
        if len(out) >= n or len(tried) >= n * 3:
            break
        if x["u"] in tried or not LOL.search(x["t"]) or SKIP.search(x["t"]) or not ok(x["t"]) or old_topic(x["t"]) or any(same(x, p) for p in out):
            continue
        tried.add(x["u"])
        u = gnews.resolve(x["u"])
        if re.search(r"dosyahaber|newsbreak|flipboard", u, re.I):
            continue
        d = artdate.published(u)
        # 구글 날짜만 오늘이고 실제로는 옛날 기사이거나, 작성일을 확인할 수 없으면 버림
        if not d or d < first or abs((datetime.fromisoformat(d) - datetime.fromisoformat(x["d"])).days) > 3:
            print("뺌", d or "날짜 모름", "(구글 " + x["d"] + ")", x["t"][:50], u[:70])
            continue
        y = {"d": d, "t": re.sub(r"\s*\|\s*[^|]{2,12}$", "", x["t"]), "u": u}
        if not any(same(y, p) for p in out):
            out.append(y)
    gnews.save()
    artdate.save()
    return sorted(out, key=lambda x: x["d"], reverse=True)


def main():
    mv = collect(MOVE_Q, lambda t: MOVE.search(t), 30)
    save("stove-news.json", mv)
    save("lck-news.json", collect(LCK_Q, lambda t: not MOVE.search(t), 40))
    arc = load("stove-archive.json")
    import artdate
    import gnews
    for a in arc[:200]:
        if "news.google.com" in a.get("u", ""):
            a["u"] = gnews.resolve(a["u"])
    gnews.save()
    have = {a["u"] for a in arc}
    def real(a):  # 옛날 기사가 오늘 날짜로 들어와 있으면 뺌
        d = artdate.published(a["u"])
        return not d or abs((datetime.fromisoformat(d) - datetime.fromisoformat(a["d"])).days) <= 3
    arc = [a for a in arc if real(a)]
    artdate.save()
    add = [x for x in mv or [] if x["u"] not in have]
    save("stove-archive.json", sorted(arc + add, key=lambda x: x["d"], reverse=True)[:800])


if __name__ == "__main__":
    main()
