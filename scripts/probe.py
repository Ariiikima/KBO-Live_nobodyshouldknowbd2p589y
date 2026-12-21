import re,sys,urllib.request,html
def get(u):
    r=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.koreabaseball.com/"})
    return urllib.request.urlopen(r,timeout=25).read().decode('utf-8','replace')
def txt(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s))).strip()
for u in ["https://www.koreabaseball.com/Record/Ranking/Top5.aspx","https://www.koreabaseball.com/Record/Ranking/Top5Hitter.aspx","https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx"]:
    try:
        s=get(u);print("==",u,len(s))
        i=s.find('rankTop5') if 'rankTop5' in s else s.find('record_result')
        print(re.findall(r'class="(?:[^"]*top5[^"]*|[^"]*rank[^"]*)"',s)[:20])
        m=re.search(r'<h4[^>]*>.*?</h4>',s,re.S);print(txt(s[i:i+2500]) if i>0 else txt(s[s.find('<table'):s.find('<table')+1500]))
    except Exception as e: print("fail",u,e)
