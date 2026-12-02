"""Generate several disposable 200-join batches and known HTTP 400s."""

import argparse
import subprocess
import sys
import time
from pathlib import Path

from concurrent_next import post


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--batches", default=8, type=int)
    parser.add_argument("--pause", default=20, type=float)
    args = parser.parse_args()
    if args.batches < 2 or args.pause < 0:
        parser.error("Use at least two batches and a nonnegative pause")
    for index in range(args.batches):
        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("concurrent_join.py")),
             "--url", args.url, "--drain"],
            check=True,
        )
        for name in ("", " ", "name\nline", "x" * 41):
            status, body = post(args.url, "/join", {"name": name})
            if status != 400:
                raise SystemExit(f"Expected HTTP 400, saw {status} {body}")
        if index < args.batches - 1:
            time.sleep(args.pause)


if __name__ == "__main__":
    main()
