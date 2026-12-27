"""구글 뉴스 RSS 링크(news.google.com/rss/articles/...)를 실제 언론사 기사 주소로 바꿈.

휴대폰 앱(홈 화면 앱)에서 구글 뉴스 링크를 열면 기사 대신 링크만 있는 중간 화면이 떠서,
저장할 때 미리 진짜 기사 주소로 바꿔 둠. 실패하면 원래 주소를 그대로 씀.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "gnews-links.json")
_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            _cache = json.load(open(CACHE_PATH, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _cache = {}
    return _cache


def save():
    if _cache is None:
        return
    items = list(_cache.items())[-1500:]
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(dict(items), f, ensure_ascii=False, separators=(",", ":"))


def _get(url, data=None, headers=None):
    h = dict(UA, **(headers or {}))
    r = urllib.request.Request(url, data=data, headers=h)
    return urllib.request.urlopen(r, timeout=15).read().decode("utf-8", "replace")


def resolve(url):
    m = re.match(r"https://news\.google\.com/(?:rss/)?articles/([^?]+)", url or "")
    if not m:
        return url
    c = _load()
    if url in c:
        return c[url]
    gid = m.group(1)
    try:
        page = _get(f"https://news.google.com/articles/{gid}?hl=ko&gl=KR&ceid=KR:ko")
        sg = re.search(r'data-n-a-sg="([^"]+)"', page)
        ts = re.search(r'data-n-a-ts="([^"]+)"', page)
        if not (sg and ts):
            return url
        inner = ["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "KR:ko", None, 1, None, None, None, None, None, 0, 1],
                                "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts.group(1)), sg.group(1)]
        body = urllib.parse.urlencode({"f.req": json.dumps([[["Fbv4je", json.dumps(inner), None, "generic"]]])}).encode()
        txt = _get("https://news.google.com/_/DotsSplashUi/data/batchexecute", body,
                   {"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        arr = json.loads(txt.split("\n\n", 1)[1])
        real = json.loads(arr[0][2])[1]
        time.sleep(0.3)
        if isinstance(real, str) and real.startswith("http"):
            c[url] = real
            return real
    except Exception as e:  # noqa: BLE001
        print("기사 주소 찾기 실패:", str(e)[:80])
    return url


if __name__ == "__main__":
    import sys
    for u in sys.argv[1:] or []:
        print(u[:60], "->", resolve(u))
