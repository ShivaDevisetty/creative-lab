"""Prepare an animated short and assemble approved footage through local Studio."""
import argparse
import json
from pathlib import Path
from urllib.parse import quote

import httpx

from studio_plan import BASE, call


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="Existing local project slug")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    draft = commands.add_parser("draft", help="Print an editable film outline")
    draft.add_argument("idea")
    draft.add_argument("--seconds", type=float, default=30)
    draft.add_argument("--fps", type=int, choices=(24, 30), default=24)
    draft.add_argument("--aspect", choices=("16:9", "9:16", "1:1"), default="16:9")
    draft.add_argument("--shots", type=int)
    draft.add_argument("--continuous", action="store_true")
    draft.add_argument("--local-ai", action="store_true")
    save = commands.add_parser("save", help="Save an edited film JSON file")
    save.add_argument("file", type=Path)
    save.add_argument("--revision", type=int, required=True)
    commands.add_parser("prompts", help="Print the saved prompt handoff and continuity checks")
    preview = commands.add_parser("preview", help="Queue a single shot using its imported footage")
    preview.add_argument("shot", type=int)
    render = commands.add_parser("render", help="Queue final assembly of the saved revision")
    render.add_argument("--approve", action="store_true", required=True)
    audit = commands.add_parser("audit", help="Compare a local CSV or JSON analytics export")
    audit.add_argument("file", type=Path)
    audit.add_argument("--source", required=True)
    audit.add_argument("--provenance", choices=("authorized", "synthetic"), required=True)
    audit.add_argument("--channel", default="")
    audit.add_argument("--metric", choices=("views", "likes_per_view", "average_seconds", "completion"), default="views")
    args = parser.parse_args()
    root = "/projects/" + quote(args.project, safe="")
    url = root + "/film-v101"
    try:
        with httpx.Client(base_url=BASE, follow_redirects=False, trust_env=False, timeout=90) as client:
            client.get("/").raise_for_status()
            if args.command == "show":
                result = call(client, url)
            elif args.command == "draft":
                body = {"idea": args.idea, "seconds": args.seconds, "aspect": args.aspect, "fps": args.fps,
                        "count": args.shots, "take": "continuous" if args.continuous else "edited", "local_ai": args.local_ai}
                result = call(client, url + "/draft", "POST", body)["film"]
            elif args.command == "save":
                result = call(client, url, "PUT", {"film": json.loads(read(args.file)), "revision": args.revision})
            elif args.command == "prompts":
                result = call(client, url + "/prompts")
            elif args.command == "audit":
                result = call(client, root + "/story-audit-v101", "POST",
                              {"encoding": "json" if args.file.suffix.lower() == ".json" else "csv",
                               "dataset": read(args.file), "source_label": args.source, "provenance": args.provenance,
                               "channel": args.channel, "metric": args.metric})
            else:
                saved = call(client, url)
                result = call(client, url + "/render", "POST", {"revision": saved["revision"],
                              "shot": getattr(args, "shot", None), "approved": args.command == "render"})
    except (OSError, httpx.HTTPError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Studio request failed: {error}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


def read(path):
    with path.open(encoding="utf-8-sig") as handle:
        value = handle.read(500001)
    if len(value) > 500000:
        raise ValueError("Use a document of at most 500,000 characters.")
    return value


if __name__ == "__main__":
    main()
