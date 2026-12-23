#!/usr/bin/env python3
"""페이지에 나오는 선수들의 기본 정보(생년월일·키·몸무게·학교·거친 팀·지명)를
KBO 공식 사이트에서 가져와 data/players.json 으로 저장한다. 주 1회 실행."""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "data", "players.json")
BASE = "https://www.koreabaseball.com"
H = {"User-Agent": "Mozilla/5.0 (KBO-Live personal fan page)", "Referer": BASE + "/"}
# 페이지 팀 코드 → KBO 팀명
TNM = {"kt": "KT", "ss": "삼성", "kia": "KIA", "lg": "LG", "ds": "두산",
       "ssg": "SSG", "lt": "롯데", "nc": "NC", "hh": "한화", "kw": "키움"}
SCHOOL = re.compile(r"(초|중|고|대|중학교|고등학교|대학교|대학|리틀\)?|\))$")


def get(url, data=None, extra=None):
    h = dict(H)
    h.update(extra or {})
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def players_in_page():
    s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    i = s.find("const PLR=")
    j = s.find("];", i)
    return re.findall(r"\['(\w+)','([^']+)','([^']*)'", s[i:j])


def pick(cands, team):
    if not cands:
        return None
    for c in cands:
        if c.get("T_NM") == TNM.get(team):
            return c
    return cands[0]


def split_career(c):
    parts = [p.strip() for p in c.split("-") if p.strip()]
    last = -1
    for i, p in enumerate(parts):
        if SCHOOL.search(p) and not re.search(r"(KIA|KT|LG|NC|SSG|SK|삼성|두산|롯데|한화|키움|넥센|히어로즈|상무|경찰)", p):
            last = i
    return parts[: last + 1], parts[last + 1:]


def search(q):
    j = json.loads(get(BASE + "/ws/Controls.asmx/GetSearchPlayer", {"name": q},
                       {"X-Requested-With": "XMLHttpRequest"}))
    return j.get("now") or []


def info(name, team):
    c = pick(search(name), team)
    if not c and " " in name:
        # 외국인 선수는 KBO 등록명이 짧은 경우가 많음 → 이름 조각으로, 같은 팀일 때만 인정
        for q in [name.replace(" ", "")] + name.split():
            c = next((x for x in search(q) if x.get("T_NM") == TNM.get(team)), None)
            if c:
                name = c.get("P_NM") or q
                break
    if not c:
        return None
    pid = str(c["P_ID"])
    out = {"pid": pid, "no": c.get("BACK_NO") or "", "hand": c.get("P_TYPE") or "",
           "link": BASE + (c.get("P_LINK") or ""), "kteam": c.get("T_NM") or ""}
    # 검색 결과 표: 등번호, 이름, 팀, 포지션, 생년월일, 체격, 출신교(경력)
    s = get(BASE + "/Player/Search.aspx?searchWord=" + urllib.parse.quote(name))
    for m in re.finditer(r"<tr>(.*?)</tr>", s, re.S):
        if f"playerId={pid}" not in m.group(1):
            continue
        tds = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", m.group(1), re.S)]
        if len(tds) >= 7:
            out["birth"] = tds[4]
            hw = re.findall(r"\d+", tds[5])
            if len(hw) >= 2:
                out["h"], out["w"] = int(hw[0]), int(hw[1])
            out["career"] = tds[6]
        break
    # 상세 페이지: 지명순위, 입단년도
    try:
        d = get(out["link"])
        i = d.find("player_basic")
        b = txt(d[i:i + 4000])
        m = re.search(r"지명순위:\s*(.*?)\s*입단년도:\s*(\S+)", b)
        if m:
            out["draft"], out["joined"] = m.group(1).strip(), m.group(2).strip()
        m = re.search(r"연봉:\s*([\d,]+\s*(?:만원|달러|원))", b)
        if m:
            out["salary"] = m.group(1).replace(" ", "")
        m = re.search(r"경력:\s*(.*?)\s*입단 계약금", b)
        if m and not out.get("career"):
            out["career"] = m.group(1).strip()
    except Exception as e:  # noqa: BLE001
        print("  상세 실패", name, repr(e)[:120])
    if out.get("career"):
        sc, tm = split_career(out["career"])
        out["school"], out["teams"] = sc, tm
    return out


def main():
    only = sys.argv[1:]  # 테스트: python fetch_players.py 김도영 구자욱
    rows = players_in_page()
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    res, ok, miss = dict(old.get("players", {})), 0, []
    for team, name, _pos in rows:
        if only and name not in only:
            continue
        try:
            r = info(name, team)
        except Exception as e:  # noqa: BLE001
            print("실패", name, repr(e)[:150])
            r = None
        if r:
            res[f"{team}|{name}"] = r
            ok += 1
            if only:
                print(json.dumps(r, ensure_ascii=False))
        else:
            miss.append(name)
        time.sleep(0.4)
    print(f"성공 {ok} / 못 찾음 {len(miss)}: {', '.join(miss)}")
    if only:
        return
    new = {"players": res}
    if new == {"players": old.get("players", {})}:
        print("변경 없음")
        return
    new["updated"] = time.strftime("%Y-%m-%d")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
