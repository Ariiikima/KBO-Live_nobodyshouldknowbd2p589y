import re, sys, urllib.request, urllib.parse, html
UA={"User-Agent":"Mozilla/5.0","Referer":"https://www.koreabaseball.com/"}
def get(u,data=None,h=None):
    hh=dict(UA);hh.update(h or {})
    r=urllib.request.Request(u,data=urllib.parse.urlencode(data).encode() if data else None,headers=hh)
    return urllib.request.urlopen(r,timeout=20).read().decode('utf-8','replace')
def txt(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s))).strip()
name=sys.argv[1] if len(sys.argv)>1 else '김도영'
for u,d in [("https://www.koreabaseball.com/ws/Controls.asmx/GetSearchPlayer",{"name":name}),]:
    try: print("== ",u,get(u,d,{"X-Requested-With":"XMLHttpRequest"})[:800])
    except Exception as e: print("== fail",u,e)
try:
    s=get("https://www.koreabaseball.com/Player/Search.aspx?searchWord="+urllib.parse.quote(name))
    i=s.find('tEx');print("== search len",len(s));
    for m in re.finditer(r'<tr>(.*?)</tr>',s,re.S):
        t=m.group(1)
        if 'playerId' in t: print(re.findall(r'playerId=(\d+)',t)[:1], re.findall(r'href="([^"]+)"',t)[:1], txt(t)[:200])
except Exception as e: print("search fail",e)
pid=sys.argv[2] if len(sys.argv)>2 else None
if pid:
  for kind in ("HitterDetail","PitcherDetail"):
    try:
        s=get(f"https://www.koreabaseball.com/Record/Player/{kind}/Basic.aspx?playerId={pid}")
        i=s.find('player_basic');print("==",kind,"basic:",txt(s[i:i+3000])[:900])
        s=get(f"https://www.koreabaseball.com/Record/Player/{kind}/Total.aspx?playerId={pid}")
        i=s.find('<table');print("==",kind,"total:",txt(s[i:i+6000])[:900])
    except Exception as e: print(kind,"fail",e)
