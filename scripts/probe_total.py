import re,sys,urllib.request,html
UA={"User-Agent":"Mozilla/5.0 (KBO-Live personal fan page)"}
def txt(s): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s))).strip()
for kind,pid in [("Hitter",sys.argv[1]),("Pitcher",sys.argv[2])]:
    for pg in ["Total","Basic"]:
        u=f"https://www.koreabaseball.com/Record/Player/{kind}Detail/{pg}.aspx?playerId={pid}"
        s=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode("utf-8","replace")
        print("=====",kind,pg,len(s))
        for t in re.findall(r'<table[^>]*>(.*?)</table>',s,re.S)[:6]:
            th=[txt(x) for x in re.findall(r'<th[^>]*>(.*?)</th>',t,re.S)]
            rows=[[txt(x) for x in re.findall(r'<td[^>]*>(.*?)</td>',tr,re.S)] for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',t,re.S)]
            rows=[r for r in rows if r]
            print("TH",th[:30]);[print("  ",r[:24]) for r in rows[:3]];print("  rows",len(rows))
