import urllib.request,urllib.parse,re,html
for q in ["프로야구 FA 계약","KBO 트레이드","프로야구 외국인 선수 계약"]:
    u="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":q+" when:7d","hl":"ko","gl":"KR","ceid":"KR:ko"})
    try:
        s=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=25).read().decode('utf-8','replace')
        items=re.findall(r'<item>(.*?)</item>',s,re.S);print("==",q,len(items))
        for it in items[:8]:
            t=html.unescape(re.search(r'<title>(.*?)</title>',it,re.S).group(1));d=re.search(r'<pubDate>(.*?)</pubDate>',it).group(1);l=re.search(r'<link>(.*?)</link>',it).group(1)
            print(d[:16],'|',t[:90],'|',l[:60])
    except Exception as e: print("fail",q,e)
