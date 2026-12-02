"""Fill a disposable empty queue, check concurrent removals, and print results."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def post(base_url, route, payload=None):
    data = b"" if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        base_url.rstrip("/") + route,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            return response.status, response.read().decode("utf-8")
    except HTTPError as error:
        return error.code, error.read().decode("utf-8")
    except (OSError, URLError) as error:
        return 0, str(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--count", type=int, default=200)
    args = parser.parse_args()
    if args.count < 2:
        parser.error("--count must be at least 2")
    names = [f"next-{index:03d}" for index in range(args.count)]
    for index, name in enumerate(names, 1):
        result = post(args.url, "/join", {"name": name})
        if result != (200, str(index)):
            raise SystemExit(f"Could not seed a known empty queue at ticket {index}: {result}")
    # A serial read proves FIFO explicitly. The remaining reads then contend.
    first = post(args.url, "/next")
    release = Event()

    def take():
        release.wait()
        return post(args.url, "/next")

    with ThreadPoolExecutor(max_workers=min(args.count, 200)) as pool:
        futures = [pool.submit(take) for _ in names[1:]]
        release.set()
        results = [first, *(future.result() for future in futures)]
    actual = Counter(body for status, body in results if status == 200)
    wanted = Counter(names)
    final = post(args.url, "/next")
    failures = [[status, body] for status, body in results if status != 200]
    print(json.dumps({
        "first": first,
        "successful": actual.total(),
        "missing": list((wanted - actual).elements()),
        "extra": list((actual - wanted).elements()),
        "errors": failures,
        "final": final,
    }, ensure_ascii=False, indent=2))
    return int(first != (200, names[0]) or actual != wanted or bool(failures) or final != (404, "empty"))


if __name__ == "__main__":
    raise SystemExit(main())
