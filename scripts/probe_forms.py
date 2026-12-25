import re, urllib.request, html
UA={"User-Agent":"Mozilla/5.0 (KBO-Live personal fan page)"}
for u in ["https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx","https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic1.aspx"]:
    s=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode("utf-8","replace")
    print("=====",u,len(s))
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>',s,re.S):
        opts=re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>',m.group(2))
        print("SELECT",m.group(1).split('$')[-1],opts[:6])
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>',s):
        n=re.search(r'name="([^"]+)"',m.group(0));v=re.search(r'value="([^"]*)"',m.group(0))
        if n and not n.group(1).startswith("__VIEWSTATE") and n.group(1)!="__EVENTVALIDATION": print("HIDDEN",n.group(1).split('$')[-1],(v.group(1) if v else "")[:60])
    print("sort links",re.findall(r"sort\('([^']+)'\)",s)[:30])
    th=re.search(r'<thead>(.*?)</thead>',s,re.S);print("thead",re.sub(r'<[^>]+>',' ',th.group(1)).split()[:30] if th else None)
    js=re.findall(r'function sort\([^)]*\)\s*\{.*?\}',s,re.S);print("sortfn",js[:1])
