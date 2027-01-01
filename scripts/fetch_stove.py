#!/usr/bin/env python3
"""이적·계약(스토브리그) 기사 제목을 모아 data/stove-news.json 으로 저장한다.
기사 본문은 가져오지 않고 제목·날짜·링크만 저장. 같은 소식을 다룬 여러 기사는 하나로 묶는다."""
import html
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "stove-news.json")
KST = timezone(timedelta(hours=9))
QUERIES = ["프로야구 FA 계약", "프로야구 트레이드", "프로야구 외국인 선수 영입", "프로야구 재계약", "프로야구 감독 선임"]
ACTION = re.compile(r"계약|영입|트레이드|잔류|이적|선임|방출|결별|합류|품었|붙잡")
SKIP = re.compile(r"\?|유력|임박|설\b|왜 |평가|숙제|딜레마|현황|AI그래픽|전망|분석|칼럼|사설|기자수첩|포토|영상|퀴즈|순위|랭킹|하루|심상치|잔혹사|비결|언제쯤|명단|미계약|선호|시장|관심|지켜보|소문|받나|할까|될까|올까|갈까|나설까|시나리오|매체|홀대|프리미어리그|K리그|NBA|KBL|배구|축구|농구|MLB 구단")
TEAMS = {"KT": "kt", "kt": "kt", "삼성": "ss", "KIA": "kia", "LG": "lg", "두산": "ds", "SSG": "ssg", "롯데": "lt",
         "NC": "nc", "한화": "hh", "키움": "kw"}
ROOT = os.path.join(os.path.dirname(__file__), "..")


def known_names():
    names = set()
    try:
        for lst in json.load(open(os.path.join(ROOT, "data", "rosters.json"), encoding="utf-8"))["teams"].values():
            names |= {x["n"] for x in lst if len(x["n"]) >= 2}
    except Exception:  # noqa: BLE001
        pass
    try:
        s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        i = s.find("const PLR=")
        names |= {n for n in re.findall(r"\['\w+','([^']+)'", s[i:s.find("];", i)]) if len(n) >= 2}
    except Exception:  # noqa: BLE001
        pass
    return names


def curated():
    """페이지에 직접 정리해 둔 소식(NEWS) — 같은 소식은 자동 목록에서 뺌."""
    try:
        s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        i = s.find("const NEWS=[")
        return [("2026-" + d.replace(".", "-"), m) for d, m in re.findall(r"\['(\d\d\.\d\d)','([^']+)'", s[i:s.find("]];", i)])]
    except Exception:  # noqa: BLE001
        return []


def tags(t, names):
    found = [n for n in names if n in t]
    found = {n for n in found if not any(n != m and n in m for m in found)}
    teams = {v for k, v in TEAMS.items() if re.search(r"(?<![A-Za-z가-힣])" + re.escape(k), t)}
    return found, teams


def near(a, b, days=4):
    return abs((datetime.fromisoformat(a) - datetime.fromisoformat(b)).days) <= days
BASEBALL = re.compile(r"프로야구|KBO|야구|투수|타자|포수|외야수|내야수|위즈|라이온즈|타이거즈|트윈스|베어스|랜더스|자이언츠|다이노스|이글스|히어로즈|kt|KT|SSG|NC|KIA|키움|삼성|두산|롯데|한화|LG")


def words(t):
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t) if w not in ("프로야구", "계약", "영입", "FA", "오피셜")}


def same(a, b):
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def fetch(q):
    u = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q + " when:14d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    s = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read().decode("utf-8", "replace")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", s, re.S):
        t = re.search(r"<title>(.*?)</title>", it, re.S)
        l = re.search(r"<link>(.*?)</link>", it, re.S)
        d = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
        if not (t and l and d):
            continue
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1))).strip()
        title = re.sub(r"\s+-\s+[^-]+$", "", title)  # 끝의 ' - 언론사' 제거
        try:
            when = parsedate_to_datetime(d.group(1)).astimezone(KST)
        except Exception:  # noqa: BLE001
            continue
        out.append({"d": when.strftime("%Y-%m-%d"), "ts": when.isoformat(), "t": title, "u": l.group(1).strip()})
    return out


def main():
    items = []
    for q in QUERIES:
        try:
            items += fetch(q)
        except Exception as e:  # noqa: BLE001
            print("실패", q, repr(e)[:120])
    if not items:
        return  # 구글 뉴스가 안 되면 지난 목록을 그대로 둠
    import artdate  # 기사 페이지에 적힌 진짜 작성일
    import gnews  # 구글 뉴스 링크 → 실제 기사 주소 (휴대폰 앱에서 바로 기사로 열리게)
    BAD = re.compile(r"dosyahaber|newsbreak|msn\.com/.*/ar-|flipboard", re.I)
    first = (datetime.now(KST) - timedelta(days=14)).strftime("%Y-%m-%d")

    def real(a):
        """기사에 적힌 날짜가 저장된 날짜와 사흘 넘게 다르면 옛날 기사"""
        d = artdate.published(a["u"])
        return not d or abs((datetime.fromisoformat(d) - datetime.fromisoformat(a["d"])).days) <= 3
    names = known_names()
    items = [x for x in items if ACTION.search(x["t"]) and BASEBALL.search(x["t"]) and not SKIP.search(x["t"]) and not artdate.old_topic(x["t"])]
    for x in items:
        n, tm = tags(x["t"], names)
        x["_n"], x["_t"] = n, tm
    # 선수 이름이 있거나, 팀 + 외국인/감독 소식만 남김 (시장 분석·종합 기사 제외)
    items = [x for x in items if x["_n"] or (x["_t"] and re.search(r"외국인|감독|아시아쿼터", x["t"]))]
    # 대표 제목: '프로야구 …'·[오피셜] 형식을 먼저, 그다음 짧은 제목
    items.sort(key=lambda x: (x["d"], x["t"].startswith("프로야구") or "[오피셜]" in x["t"] or "[공식발표]" in x["t"], -len(x["t"])), reverse=True)
    cur = curated()

    def dup(a, b_t, b_d, b_n=None, b_tm=None):
        if not near(a["d"], b_d):
            return False
        if b_n is None:
            b_n, b_tm = tags(b_t, names)
        if a["_n"] & b_n:
            return True
        if a["_n"] and b_n:
            return False
        if a["_t"] & b_tm:
            stop = {"영입", "계약", "재계약", "완료", "외국인", "투수", "타자", "프로야구", "FA", "공식발표", "오피셜", "선수",
                    "총액", "만달러", "달러", "구성", "아시아", "쿼터", "아시아쿼터"} | set(TEAMS)
            def words(t):
                out = set()
                for w in re.findall(r"[가-힣A-Za-z]{2,}", t):
                    if len(w) > 2 and w[-1] in "와과를을이가는은의로도":
                        w = w[:-1]
                    if w not in stop:
                        out.add(w)
                return out
            if "외국인" in a["t"] and "외국인" in b_t and near(a["d"], b_d, 0):
                return True
            return bool(words(a["t"]) & words(b_t)) and (not a["_n"] or not b_n)
        return False
    picked, tried = [], set()
    for x in items:
        if len(picked) >= 30 or len(tried) >= 90:
            break
        if x["u"] in tried:
            continue
        if any(dup(x, p["t"], p["d"], p["_n"], p["_t"]) for p in picked):
            continue
        if any(dup(x, m, d) for d, m in cur):
            continue
        tried.add(x["u"])
        # 구글은 몇 년 전 기사에 오늘 날짜를 붙여 줄 때가 있어서, 기사 페이지의 진짜 작성일을 확인
        u = gnews.resolve(x["u"])
        if BAD.search(u):
            continue
        d = artdate.published(u)
        if not d or d < first or not real({"u": u, "d": x["d"]}):
            print("뺌", d or "날짜 모름", "(구글 " + x["d"] + ")", x["t"][:50], u[:70])
            continue
        x["u"], x["d"] = u, d
        if any(dup(x, m, c) for c, m in cur):
            continue
        picked.append(x)
    picked = sorted(picked, key=lambda x: (x["d"], x["ts"]), reverse=True)
    for p in picked:
        for k in ("ts", "_n", "_t"):
            p.pop(k, None)
    print("이적·계약 소식", len(picked), "건")
    try:
        old = json.load(open(OUT, encoding="utf-8")).get("items")
    except Exception:  # noqa: BLE001
        old = None
    # 선수 프로필용 보관함 (14일이 지나도 남김)
    arc_path = os.path.join(ROOT, "data", "stove-archive.json")
    try:
        arc = json.load(open(arc_path, encoding="utf-8")).get("items", [])
    except Exception:  # noqa: BLE001
        arc = []
    for a in arc[:200]:  # 예전에 저장한 구글 링크도 조금씩 바꿔 둠
        if "news.google.com" in a.get("u", ""):
            a["u"] = gnews.resolve(a["u"])
    arc = [a for a in arc if not BAD.search(a["u"]) and real(a)]
    gnews.save()
    artdate.save()
    have = {a["u"] for a in arc}
    add = [x for x in picked if x["u"] not in have]
    arc = sorted(arc + add, key=lambda x: x["d"], reverse=True)[:800]
    if True:
        with open(arc_path, "w", encoding="utf-8") as f:
            json.dump({"items": arc}, f, ensure_ascii=False, separators=(",", ":"))
    if old == picked:
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"items": picked}, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
