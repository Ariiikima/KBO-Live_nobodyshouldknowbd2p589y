import json,sys,urllib.request,urllib.parse,re,html
H={"User-Agent":"Mozilla/5.0","Referer":"https://www.koreabaseball.com/Schedule/GameCenter/Main.aspx","X-Requested-With":"XMLHttpRequest"}
def post(p,d):
    r=urllib.request.Request("https://www.koreabaseball.com"+p,data=urllib.parse.urlencode(d).encode(),headers=H)
    return urllib.request.urlopen(r,timeout=25).read().decode('utf-8','replace')
def txt(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',str(s or '')))).strip()
gid,sr=sys.argv[1],sys.argv[2]
r=post("/ws/Schedule.asmx/GetLineUpAnalysis",{"leId":"1","srId":sr,"seasonId":gid[:4],"gameId":gid})
print(len(r))
try:
    j=json.loads(r)
    def walk(v,d=0,k='root'):
        if isinstance(v,list):
            print(' '*d+f'LIST {k} {len(v)}')
            for i,x in enumerate(v[:6]): walk(x,d+2,f'{k}[{i}]')
        elif isinstance(v,dict):
            for kk,vv in list(v.items())[:30]: walk(vv,d+2,kk)
        elif isinstance(v,str) and v.startswith('{') and 'rows' in v:
            t=json.loads(v);print(' '*d+'TABLE',k,[[txt(c.get('Text')) for c in h.get('row',[])] for h in t.get('headers',[])],[[txt(c.get('Text')) for c in x.get('row',[])] for x in t.get('rows',[])][:4])
        else: print(' '*d+f'{k}={str(v)[:100]}')
    walk(j)
except Exception as e: print('raw',r[:1500],e)
