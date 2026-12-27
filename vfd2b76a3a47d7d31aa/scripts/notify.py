"""휴대폰 알림 (ntfy 앱).

업데이트 때마다 실행되어, 지난번에 보낸 것과 비교해 새로 생긴 것만 알림으로 보냄.
- 소식 채널  : 새 스토브리그(이적·계약) 소식, 새 LCK 소식
- 팀별 채널  : 그 팀 경기의 경기 시작 · 경기 종료(점수)

ntfy 앱에서 아래 채널 이름을 구독하면 알림을 받을 수 있음.
  {PREFIX}-news   소식
  {PREFIX}-t1     T1 경기 (팀 코드는 TEAMS 참고)
보낸 기록은 data/notified.json에 저장 (같은 알림을 두 번 보내지 않도록).
"""
import json
import os
import sys
import urllib.request

PREFIX = os.environ.get("NTFY_PREFIX") or "lcklive-7hq2vm4xke"
SERVER = "https://ntfy.sh"
_REPO = (os.environ.get("GITHUB_REPOSITORY") or "ariiikima/LCK-Live").split("/")
SITE = os.environ.get("LCK_SITE") or f"https://{_REPO[0].lower()}.github.io/{_REPO[1]}/vfd2b76a3a47d7d31aa/"
ROOT = os.path.join(os.path.dirname(__file__), "..")
STATE = os.path.join(ROOT, "data", "notified.json")
TEAMS = {"gen": "젠지", "hle": "한화생명", "t1": "T1", "dk": "디플러스", "kt": "kt",
         "bro": "브리온", "ns": "농심", "bfx": "피어엑스", "krx": "DRX", "dns": "DN"}
MAX_NEWS = 5  # 한 번에 너무 많이 쌓이지 않도록


def load(name, default):
    try:
        with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def send(topic, title, message, click=SITE, tags=None):
    body = {"topic": f"{PREFIX}-{topic}", "title": title, "message": message, "click": click}
    if tags:
        body["tags"] = tags
    req = urllib.request.Request(SERVER, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15).read()
        print("알림:", topic, "|", title, "|", message)
        return True
    except Exception as e:  # noqa: BLE001
        print("알림 실패:", topic, e, file=sys.stderr)
        return False


EVENTS = []  # 앱 알림(Cloudflare 알림 서버)이 가져가는 목록


def emit(topics, title, message, click, eid):
    """ntfy로 보내고, 앱 알림용 목록에도 남김."""
    try:
        import gnews
        click = gnews.resolve(click)
    except Exception:  # noqa: BLE001
        pass
    ok = all(send(t, title, message, click=click, tags=["video_game"]) for t in topics)
    from datetime import datetime, timezone, timedelta
    EVENTS.append({"id": eid, "topics": topics, "title": title, "body": message, "url": click,
                   "t": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")})
    return ok


def save_events():
    path = os.path.join(ROOT, "data", "push-events.json")
    old = load("push-events.json", {}).get("events", [])
    # 예전 알림의 구글 뉴스 링크도 실제 기사 주소로 (받은 알림 목록에서 바로 기사로 열리게)
    fixed = False
    try:
        import gnews
        for e in old + EVENTS:
            if "news.google.com" in (e.get("url") or ""):
                u = gnews.resolve(e["url"])
                if u != e["url"]:
                    e["url"], fixed = u, True
            if __import__("re").search(r"dosyahaber|newsbreak|flipboard", e.get("url") or ""):
                e["url"], fixed = SITE + "#news", True  # 믿기 어려운 사이트면 앱의 소식 탭으로
        gnews.save()
    except Exception as ex:  # noqa: BLE001
        print("기사 주소 바꾸기 건너뜀:", ex)
    if not EVENTS and not fixed:
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"events": (old + EVENTS)[-40:]}, f, ensure_ascii=False, indent=0)



# ---------- 같은 소식 다시 보내지 않기 ----------
import re as _re
from datetime import datetime as _dt, timedelta as _td, timezone as _tz
_KST = _tz(_td(hours=9))
_TEAMW = {"T1","젠지","Gen.G","GEN","한화생명","HLE","디플러스","기아","DK","kt","KT","브리온","농심","피어엑스","DRX","DN","LCK","LoL","롤"}
_GENERIC = {"프로야구", "오피셜", "공식발표", "단독", "속보", "영입", "계약", "재계약", "완료", "연봉", "역대", "최고", "최고액", "구단",
            "외국인", "선수", "투수", "타자", "포수", "내야수", "외야수", "감독", "코치", "트레이드", "이적", "결별", "합류", "만에", "올해", "내년",
            "시즌", "금액", "대우", "기록", "확정", "발표", "공식", "결국", "모두", "이번", "우승", "주역", "새로", "깜짝", "것", "있다", "없다"}


def _toks(t):
    out = set()
    for w in _re.findall(r"[가-힣A-Za-z0-9.]{2,}", t):
        if len(w) > 2 and w[-1] in "은는이가을를과와의도에로만":
            w = w[:-1]
        out.add(w)
    return out


def same_story(a, b):
    A, B = _toks(a), _toks(b)
    shared = A & B
    key = {w for w in shared if w not in _GENERIC and w not in _TEAMW}
    if key and len(shared) >= 2:
        return True
    return bool(A and B) and len(shared) / min(len(A), len(B)) >= 0.5


def recent(d, days=1):
    """기사 날짜(YYYY-MM-DD)가 오늘 또는 어제(한국 시각)인지"""
    try:
        return d >= (_dt.now(_KST) - _td(days=days)).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return False

def main():
    first = not os.path.exists(STATE)
    st = load("notified.json", {})
    sent_news = set(st.get("news", []))
    sent_game = set(st.get("games", []))
    out_news, out_game = [], []

    # 1) 새 스토브리그 소식 (오래된 것부터 보냄)
    items = (load("stove-news.json", {}) or {}).get("items") or []
    told = st.get("told")  # 이미 알린 소식 제목 (같은 소식의 다른 기사도 다시 안 보냄)
    if told is None:  # 이 기능을 처음 켤 때: 지금까지의 소식은 모두 이미 알린 것으로
        told = [x["t"] for x in items] + [x["t"] for x in (load("kbo-news.json", {}) or load("lck-news.json", {}) or {}).get("items", [])]
    fresh = [x for x in items if x.get("u") and x["u"] not in sent_news and x.get("t") not in sent_news]
    news_new = []
    for x in fresh:
        if not recent(x.get("d", "")) or any(same_story(x["t"], t) for t in told + [y["t"] for y in news_new]):
            continue
        news_new.append(x)
    if first:
        out_news = [x["u"] for x in items]  # 처음 켤 때 이미 있던 소식은 보내지 않음
    else:
        for x in reversed(news_new[:MAX_NEWS]):  # 새 소식 몇 건만, 오래된 것부터
            emit(["news"], "이적·계약 소식", x["t"], x["u"], "n:" + x["u"][-40:])
        out_news = [x["u"] for x in fresh]
        told = told + [x["t"] for x in news_new[:MAX_NEWS]]

    # 1-2) 새 LCK 소식 (공지·보도자료)
    kitems = (load("lck-news.json", {}) or {}).get("items") or []
    seeded = "lck" in st
    sent_kbo = set(st.get("lck", []))
    kfresh = [x for x in kitems if x.get("u") and x["u"] not in sent_kbo]
    kfresh_send = []
    for x in kfresh:
        if recent(x.get("d", "")) and not any(same_story(x["t"], t) for t in told + [y["t"] for y in kfresh_send]):
            kfresh_send.append(x)
    if seeded and not first:
        told = told + [x["t"] for x in kfresh_send[:2]]
        for x in reversed(kfresh_send[:2]):
            emit(["news"], "LCK 소식", x["t"], x["u"], "k:" + x["u"][-40:])
    out_kbo = [x["u"] for x in kfresh]

    # 2) 경기: 경기 시작 · 경기 종료
    live = load("live.json", {}) or {}
    names = {k: v.get("s") or k for k, v in (live.get("teams") or {}).items()}
    comps = {"cup": "LCK컵", "msi": "MSI", "wor": "롤드컵", "fst": "퍼스트 스탠드", "ewc": "EWC", "kespa": "KeSPA컵"}
    games = {}
    for g in (live.get("upcoming") or []) + (live.get("games") or []):
        if g.get("id"):
            games[g["id"]] = g
    for gid, g in games.items():
        a, h = g.get("away"), g.get("home")
        if a not in TEAMS and h not in TEAMS:  # LCK 팀이 나오는 경기만
            continue
        an, hn = TEAMS.get(a) or names.get(a, a), TEAMS.get(h) or names.get(h, h)
        md = (g.get("date") or "")[5:].replace("-", ".")
        events = []
        if g.get("state") in ("진행", "종료"):
            events.append(("start", f"경기 시작 · {an} vs {hn}", f"{comps.get(g.get('comp'), 'LCK')} 경기가 시작됐어요."))
        if g.get("state") == "종료":
            s1, s2 = g.get("as"), g.get("hs")
            win = an if (s1 or 0) > (s2 or 0) else hn if (s2 or 0) > (s1 or 0) else ""
            events.append(("end", f"경기 종료 · {an} {s1} : {s2} {hn}",
                           f"{win} 승리" if win else "무승부"))
        if g.get("state") == "취소":
            events.append(("cancel", f"경기 취소 · {an} vs {hn}", f"{md} {g.get('note') or '경기가 취소됐어요.'}"))
        for kind, title, msg in events:
            key = f"{gid}:{kind}"
            if key in sent_game:
                continue
            # 시작 알림을 놓쳤는데 이미 끝났으면 종료 알림만
            if (kind == "start" and g.get("state") == "종료"):
                out_game.append(key)
                continue
            if first:
                out_game.append(key)
                continue
            ok = emit([t for t in (a, h) if t in TEAMS], title, msg, SITE, key)
            if ok:
                out_game.append(key)

    save_events()
    if not first and seeded and "told" in st and not out_news and not out_game and not out_kbo:
        print("새 알림 없음")
        return
    keep_news = (list(sent_news) + out_news)[-300:]
    keep_game = (list(sent_game) + out_game)[-600:]
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"news": keep_news, "games": keep_game, "lck": (list(sent_kbo) + out_kbo)[-300:], "told": told[-150:]}, f, ensure_ascii=False, indent=0)
    print("보낸 기록 저장", len(out_news), len(out_game))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        topic = sys.argv[2] if len(sys.argv) > 2 else "news"
        send(topic, "LCK 라이브 알림 테스트", "알림이 잘 오면 설정 끝이에요 🎮")
    else:
        main()
