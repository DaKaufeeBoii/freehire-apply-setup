#!/usr/bin/env python3
"""Send a push notification via ntfy.sh.

Usage:
    python notify_ntfy.py --topic <topic> --title <title> --message <message>
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request


def send_ntfy(topic: str, title: str, message: str, priority: str = "default", tags: str = "briefcase") -> None:
    url = f"https://ntfy.sh/{topic}"
    req = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": priority,
            "Tags": tags,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        print(f"[ntfy] Sent ({resp.status}) to {url}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", default=os.environ.get("NTFY_TOPIC", "").strip())
    parser.add_argument("--title", required=True)
    parser.add_argument("--message", required=True)
    parser.add_argument("--priority", default="default")
    parser.add_argument("--tags", default="briefcase")
    args = parser.parse_args()

    if not args.topic:
        print("[ntfy] Missing topic. Pass --topic or set NTFY_TOPIC.", file=sys.stderr)
        sys.exit(1)

    send_ntfy(args.topic, args.title, args.message, args.priority, args.tags)


if __name__ == "__main__":
    main()
