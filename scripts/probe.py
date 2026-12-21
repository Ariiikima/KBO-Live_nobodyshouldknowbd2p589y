import re,urllib.request,html
r=urllib.request.Request("https://www.koreabaseball.com/Record/Ranking/Top5.aspx",headers={"User-Agent":"Mozilla/5.0"})
s=urllib.request.urlopen(r,timeout=25).read().decode('utf-8','replace')
blocks=s.split('class="player_top5"')
print(len(blocks)-1)
for b in blocks[1:3]:
    b=b[:2500];b=re.sub(r'\s+',' ',b);print(re.sub(r'(src|href|onclick|style)="[^"]*"','',b)[:1800]);print('-----')
def txt(x): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',x))).strip()
for b in blocks[1:]:
    t=re.search(r'<strong[^>]*>(.*?)</strong>',b,re.S)
    print(txt(t.group(1)) if t else '?', '|', txt(b[:1500])[:200])
