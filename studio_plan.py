"""Run the V10 production contract through a running local Studio."""
import argparse
import json
from pathlib import Path
from urllib.parse import quote

import httpx

BASE = "http://127.0.0.1:8765"


def call(client, path, method="GET", data=None):
    response = client.request(method, "/api" + path, json=data, headers={"X-Studio-Request": "1"})
    try:
        result = response.json()
    except ValueError:
        response.raise_for_status()
        raise RuntimeError("Studio returned an invalid response") from None
    if not response.is_success:
        raise RuntimeError(result.get("detail", "Studio could not complete the request"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="Local project slug")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    load = commands.add_parser("requirement")
    load.add_argument("file", type=Path, help="UTF-8 plain text containing the original request")
    load.add_argument("--footage", action="append", help="Name of an existing source asset. Repeat as needed.")
    load.add_argument("--confirm-rights", action="store_true")
    commands.add_parser("analyze")
    commands.add_parser("reference")
    commands.add_parser("validate")
    previews = commands.add_parser("previews")
    previews.add_argument("--slot", type=int, choices=range(1, 7))
    final = commands.add_parser("final")
    final.add_argument("variant")
    final.add_argument("--approve", action="store_true", required=True)
    options = parser.parse_args()
    prefix = "/projects/" + quote(options.project, safe="") + "/production-v10"
    try:
        with httpx.Client(base_url=BASE, follow_redirects=False, trust_env=False, timeout=90) as client:
            client.get("/").raise_for_status()
            project = call(client, prefix)
            if options.command == "show":
                data = project
            elif options.command == "requirement":
                with options.file.open(encoding="utf-8", newline="") as prompt:
                    text = prompt.read(16001)
                if len(text) > 16000:
                    raise ValueError("Creative requirements allow up to 16,000 characters")
                draft = {**project["draft"], "text": text}
                if options.footage is not None:
                    draft.update(footage=options.footage, rights=options.confirm_rights)
                data = call(client, prefix + "/requirement", "PUT", draft)
            elif options.command == "final":
                data = call(client, prefix + "/final", "POST", {"variant": options.variant, "approved": options.approve})
            else:
                body = {"revision": project["revision"]}
                if options.command == "previews":
                    body["slot"] = options.slot
                data = call(client, prefix + "/" + options.command, "POST", body)
    except (OSError, httpx.HTTPError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Studio request failed: {exc}\n")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
