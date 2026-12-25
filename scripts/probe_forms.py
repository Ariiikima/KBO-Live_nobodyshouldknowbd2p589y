import re, urllib.request
UA={"User-Agent":"Mozilla/5.0 (KBO-Live personal fan page)"}
s=urllib.request.urlopen(urllib.request.Request("https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx",headers=UA),timeout=25).read().decode("utf-8","replace")
for m in re.finditer(r'<select[^>]*>',s): print(m.group(0)[:400])
print(re.findall(r'<option selected="selected" value="(\d{4})"',s))
i=s.find('function sort(colName)');print(s[i:i+1200])
