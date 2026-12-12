"""Find YouTube videos for given search phrases (public search page), keep ones with >= min comments later."""
import re, sys, requests, json
from pathlib import Path
QUERIES = ["urban company review", "urban company honest review", "urban company vs local",
 "urban company ac service experience", "urban company deep cleaning review", "urban company plumber",
 "urban company electrician review", "urban company bathroom cleaning", "urban company salon at home review",
 "urban company experience hindi", "urban company scam", "local maid vs urban company", "snabbit review",
 "home deep cleaning service india", "ac servicing at home india", "urban company kitchen cleaning",
 "urban company pest control review", "urban company sofa cleaning"]
H={"User-Agent":"Mozilla/5.0","Accept-Language":"en-IN,en;q=0.9"}
out={}
for q in QUERIES:
    t=requests.get("https://www.youtube.com/results",params={"search_query":q},headers=H,timeout=30).text
    for vid,title in re.findall(r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"(.*?)"\}',t)[:8]:
        out.setdefault(vid,(q,title))
p=Path(__file__).parent/"youtube_videos.txt"
p.write_text("\n".join(f"{v}  # {q} | {t[:80]}" for v,(q,t) in out.items()))
print(len(out),"videos")
