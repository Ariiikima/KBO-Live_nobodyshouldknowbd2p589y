import re, urllib.request, html
UA={"User-Agent":"Mozilla/5.0 (KBO-Live personal fan page)"}
for u in ["https://www.koreabaseball.com/Record/TeamRank/TeamRankDaily.aspx","https://www.koreabaseball.com/Record/Ranking/Top5.aspx","https://www.koreabaseball.com/Record/TeamRank/TeamRank.aspx"]:
    try:
        s=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode("utf-8","replace")
    except Exception as e:
        print(u,"ERR",e);continue
    print("=====",u,len(s))
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>',s,re.S):
        opts=re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>',m.group(2))
        print("SELECT",m.group(1),opts[:8])
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>',s):
        n=re.search(r'name="([^"]+)"',m.group(0));v=re.search(r'value="([^"]*)"',m.group(0))
        if n and not n.group(1).startswith("__VIEWSTATE") and n.group(1)!="__EVENTVALIDATION": print("HIDDEN",n.group(1),(v.group(1) if v else "")[:60])
    for m in re.finditer(r'(btn\w*|ucDatePicker\w*|hfSearchDate|lnkPrev\w*|btnPrev\w*|btnCalendar\w*)',s): pass
    print("buttons",sorted(set(re.findall(r'name="(ctl00[^"]*(?:btn|Btn|lnk|Date|date)[^"]*)"',s)))[:20])
    print("postbacks",sorted(set(re.findall(r"__doPostBack\('([^']+)'",s)))[:20])
