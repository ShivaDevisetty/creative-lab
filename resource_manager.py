import argparse
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent/"resources"
def load(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))
def main():
    p=argparse.ArgumentParser(description="Creative resource discovery")
    s=p.add_subparsers(dest="cmd",required=True)
    for cmd in ("list","fonts"):
        q=s.add_parser(cmd);q.add_argument("--category")
    s.add_parser("styles");s.add_parser("logos")
    a=p.parse_args()
    if a.cmd=="list": rows=load("catalog.json")["entries"]
    elif a.cmd=="fonts": rows=load("fonts.json")["families"]
    elif a.cmd=="styles": rows=load("styles.json")
    else: rows=load("logo-styles.json")
    category=getattr(a,"category",None)
    if category: rows=[r for r in rows if r.get("category")==category]
    print(json.dumps(rows,indent=2,ensure_ascii=False))
if __name__=="__main__":
    main()
