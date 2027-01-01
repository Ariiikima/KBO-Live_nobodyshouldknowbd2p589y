"""기사 원문 페이지에서 진짜 작성일을 읽음.

구글 뉴스는 몇 년 전 기사를 다시 수집하면서 오늘 날짜를 붙여 줄 때가 있어서(예: 2022년 롤드컵 기사),
구글이 준 날짜를 믿지 않고 기사 페이지에 적힌 날짜를 확인한다. 못 찾으면 빈 값 → 그 기사는 쓰지 않음.
"""
import html
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml", "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6"}
KST = timezone(timedelta(hours=9))
CACHE_PATH = os.path.join(os.environ.get("LOL_DATA") or os.path.join(os.path.dirname(__file__), "..", "data"), "news-dates.json")
TRIES = 3
_cache = None
YMD = r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})"
META = re.compile(r"(?:published_?time|date_?published|pubdate|publish[-_]?date|pub_date|dc\.date(?:\.issued)?|sailthru\.date|article:published|regdate|reg_date)", re.I)


def old_topic(t):
    """제목이 지난 해 이야기인지 (2022 한국시리즈, 2026 시즌 결산 …)"""
    now = datetime.now(timezone(timedelta(hours=9)))
    season = now.year + 1 if (now.month, now.day) >= (11, 15) else now.year  # 한국시리즈가 끝나면 다음 시즌
    ys = [int(y) for y in re.findall(r"(?<!\d)(20[12]\d)(?!\d)", t)] + [2000 + int(y) for y in re.findall(r"(?<!\d)['’‘](\d{2})(?!\d)", t)]
    return bool(ys) and max(ys) < season


def season_start():
    """지금 시즌 소식이 시작되는 날 (지난해 한국시리즈가 끝난 11월 15일)"""
    now = datetime.now(timezone(timedelta(hours=9)))
    return f"{now.year if (now.month, now.day) >= (11, 15) else now.year - 1}-11-15"


def _mk(y, m, d):
    try:
        x = date(int(y), int(m), int(d))
        return x if 2009 <= x.year <= datetime.now(KST).year + 1 else None
    except ValueError:
        return None


def _iso(s):
    """메타 태그 값 → 한국 날짜"""
    s = html.unescape(s).strip()
    m = re.match(r"(20\d{2}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2})?(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})", s)
    if m:
        z = "+00:00" if m[3] == "Z" else m[3] if ":" in m[3] else m[3][:3] + ":" + m[3][3:]
        try:
            return datetime.fromisoformat(f"{m[1]}T{m[2]}:00{z}").astimezone(KST).date()
        except ValueError:
            pass
    m = re.match(YMD, s) or re.match(r"(20\d{2})(\d{2})(\d{2})", s)
    return _mk(*m.groups()) if m else None


def parse(page, url=""):
    """(날짜, 찾은 방법). 작성일로 표시된 값이 여럿이면 가장 이른 것."""
    found = []
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        k = re.search(r"(?:property|name|itemprop)\s*=\s*[\"']([^\"']+)", tag, re.I)
        v = re.search(r"content\s*=\s*[\"']([^\"']+)", tag, re.I)
        if k and v and META.search(k[1]):
            found.append(_iso(v[1]))
    found += [_iso(v) for v in re.findall(r"\"datePublished\"\s*:\s*\"([^\"]+)", page)[:1]]
    found = [x for x in found if x]
    if found:
        return min(found), "meta"
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S | re.I)
    m = re.search(r"<time\b[^>]*datetime\s*=\s*[\"']([^\"']+)", text, re.I)
    if m and _iso(m[1]):
        return _iso(m[1]), "time"
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    for m in re.finditer(r"(?:입력|등록|승인|작성|발행|송고|게시|기사전송)\s*(?:일시|일자|일|시간|날짜)?\D{0,12}" + YMD, text):
        x = _mk(*m.groups())
        if x:
            return x, "label"
    for m in re.finditer(YMD + r"\D{0,6}\d{1,2}:\d{2}", text):
        x = _mk(*m.groups())
        if x and not re.search(r"편집|업데이트|현재|수정|갱신", text[max(0, m.start() - 14):m.start()]):
            return x, "text"
    m = re.search(r"(?<!\d)(20\d{2})/?(\d{2})/?(\d{2})", url)
    if m and _mk(*m.groups()):
        return _mk(*m.groups()), "url"
    return None, ""


def _load():
    global _cache
    if _cache is None:
        try:
            with open(CACHE_PATH, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:  # noqa: BLE001
            _cache = {}
    return _cache


def save():
    if _cache is not None:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(dict(list(_cache.items())[-1500:]), f, ensure_ascii=False, separators=(",", ":"))


def lookup(url):
    if "news.google.com" in url or not url.startswith("http"):
        return None, "google"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=12) as r:
        b, ct = r.read(1_500_000), r.headers.get("Content-Type") or ""
    m = re.search(r"charset\s*=\s*[\"']?([\w-]+)", ct) or re.search(rb"charset\s*=\s*[\"']?([\w-]+)", b[:3000])
    enc = (m[1] if isinstance(m[1], str) else m[1].decode()) if m else "utf-8"
    try:
        page = b.decode({"euc-kr": "cp949", "ks_c_5601-1987": "cp949"}.get(enc.lower(), enc), "replace")
    except LookupError:
        page = b.decode("utf-8", "replace")
    return parse(page, url)


def published(url):
    """'YYYY-MM-DD' 또는 못 찾으면 ''. 실패는 세 번까지만 다시 시도."""
    c = _load()
    v = c.get(url, 0)
    if isinstance(v, str):
        return v
    if v >= TRIES:
        return ""
    try:
        d, _ = lookup(url)
    except Exception as e:  # noqa: BLE001
        print("기사 날짜 확인 실패", url[:70], repr(e)[:60])
        d, _ = parse("", url)  # 페이지를 못 열어도 주소에 날짜가 있으면 씀
    c[url] = d.isoformat() if d else v + 1
    return c[url] if d else ""
