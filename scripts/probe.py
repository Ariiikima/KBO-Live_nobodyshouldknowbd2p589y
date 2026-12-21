import re,urllib.request,html
def txt(x): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',x))).strip()
for u in ["https://www.koreabaseball.com/MediaNews/News/BreakingNews/List.aspx","https://www.koreabaseball.com/MediaNews/Notice/List.aspx"]:
    try:
        s=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=25).read().decode('utf-8','replace')
        print("==",u,len(s))
        links=re.findall(r'<a[^>]+href="([^"]*View\.aspx\?bdSe=\d+[^"]*)"[^>]*>(.*?)</a>',s,re.S)
        for h,t in links[:12]: print(h,'|',txt(t)[:80])
        i=s.find('View.aspx?bdSe=');print(re.sub(r'\s+',' ',s[i-600:i+700]))
    except Exception as e: print("fail",u,e)
