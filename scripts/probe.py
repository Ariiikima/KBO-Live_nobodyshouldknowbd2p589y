import re, sys, json, urllib.request, urllib.parse, html, http.cookiejar
cj=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
UA={"User-Agent":"Mozilla/5.0","Referer":"https://www.koreabaseball.com/"}
def get(u,data=None,h=None):
    hh=dict(UA);hh.update(h or {})
    r=urllib.request.Request(u,data=urllib.parse.urlencode(data).encode() if data is not None else None,headers=hh)
    return op.open(r,timeout=25).read().decode('utf-8','replace')
def txt(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s))).strip()
mode=sys.argv[1]
if mode=='roster':
    u="https://www.koreabaseball.com/Player/Search.aspx"
    s=get(u)
    sel=re.findall(r'<select name="([^"]+)"[^>]*>(.*?)</select>',s,re.S)
    for n,b in sel: print("SELECT",n,re.findall(r'value="([^"]*)"[^>]*>([^<]*)<',b)[:15])
    hid=dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"',s))
    print("HIDDEN",list(hid))
    btns=re.findall(r'<(?:input|a)[^>]+(?:name|id)="([^"]*(?:Search|search|btn)[^"]*)"',s);print("BTN",btns[:20])
    tn=[n for n,_ in sel if 'Team' in n or 'team' in n]
    if tn:
        d=dict(hid);d[tn[0]]='KT';d['__EVENTTARGET']=tn[0];d['__EVENTARGUMENT']=''
        for n,_ in sel:
            if n!=tn[0]: d.setdefault(n,'')
        s2=get(u,d,{"Content-Type":"application/x-www-form-urlencoded"})
        rows=[txt(m) for m in re.findall(r'<tr>(.*?)</tr>',s2,re.S) if 'playerId' in m]
        print("ROWS",len(rows),rows[:3])
        print("PAGER",re.findall(r"__doPostBack\('([^']+)'",s2)[:30])
        i=s2.find('검색결과');print("COUNT",txt(s2[i-200:i+300]) if i>0 else '')
elif mode=='box':
    gid=sys.argv[2]
    for sr in ['3','4','5','7','0']:
        try:
            r=get("https://www.koreabaseball.com/ws/Schedule.asmx/GetBoxScoreScroll",{"leId":"1","srId":sr,"seasonId":gid[:4],"gameId":gid},{"X-Requested-With":"XMLHttpRequest"})
            print("== sr",sr,len(r),r[:1500]);
            if len(r)>500: break
        except Exception as e: print("fail",sr,e)
    try:
        r=get("https://www.koreabaseball.com/ws/Schedule.asmx/GetScoreBoardScroll",{"leId":"1","srId":sr,"seasonId":gid[:4],"gameId":gid},{"X-Requested-With":"XMLHttpRequest"})
        print("== scoreboard",r[:1500])
    except Exception as e: print("sb fail",e)
elif mode=='day':
    r=get("https://www.koreabaseball.com/ws/Main.asmx/GetKboGameList",{"leId":"1","srId":"0,1,3,4,5,6,7,8,9","date":sys.argv[2]},{"X-Requested-With":"XMLHttpRequest"})
    j=json.loads(r)
    for g in j.get('game',[]): print({k:g[k] for k in list(g)[:60]})
