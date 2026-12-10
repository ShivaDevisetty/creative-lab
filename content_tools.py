"""Local deterministic writing diagnostics, not a virality predictor."""
import argparse,json,re
from pathlib import Path
def words(text):
    return re.findall(r"\b[\w]+(?:['’][\w]+)?\b",text)
def hooks(text):
    rows=[]
    for line in text.splitlines():
        line=line.strip()
        if not line:continue
        n=len(words(line));score=50;notes=[]
        if 3<=n<=12:score+=20
        else:notes.append("Review opening length")
        if re.search(r"\d",line):score+=10;notes.append("Verify numeric claim")
        if line.endswith("?"):score+=5
        if re.match(r"(?i)^(hey guys|hello everyone|stop scrolling)\b",line):score-=20;notes.append("Generic opening")
        if n>20:score-=10
        rows.append({"hook":line,"words":n,"heuristic_score":max(0,min(100,score)),"review":notes})
    return sorted(rows,key=lambda r:r["heuristic_score"],reverse=True)
def beats(text,wpm=150):
    if not 60<=wpm<=240:raise ValueError("WPM must be 60-240")
    lines=[x.strip() for x in text.splitlines() if x.strip()]
    elapsed=0;out=[]
    for line in lines:
        duration=len(words(line))*60/wpm
        if duration<=0:continue
        out.append({"start":round(elapsed,3),"end":round(elapsed+duration,3),"text":line})
        elapsed+=duration
    return {"estimated_seconds":round(elapsed,3),"wpm":wpm,"beats":out,"timing":"estimate, not audio alignment"}
def main():
    p=argparse.ArgumentParser();p.add_argument("command",choices=["hooks","beats"]);p.add_argument("file");p.add_argument("--wpm",type=int,default=150);a=p.parse_args()
    text=Path(a.file).read_text(encoding="utf-8")
    print(json.dumps(hooks(text) if a.command=="hooks" else beats(text,a.wpm),indent=2,ensure_ascii=False))
if __name__=="__main__":main()
