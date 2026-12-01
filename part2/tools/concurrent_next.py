"""Send concurrent next requests to an existing queue."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--workers", type=int, default=200)
    args = parser.parse_args()

    if args.count < 1 or args.workers < 1:
        parser.error("count and workers must be positive")

    base = args.url.rstrip("/")
    start = threading.Event()

    def post_next():
        start.wait()
        request = Request(base + "/next", data=b"", method="POST")

        try:
            with urlopen(request, timeout=60) as response:
                return response.status, response.read().decode("utf-8")
        except HTTPError as error:
            return error.code, error.read().decode("utf-8")
        except (URLError, OSError) as error:
            return 0, str(error)

    with ThreadPoolExecutor(max_workers=min(args.workers, args.count)) as pool:
        futures = [pool.submit(post_next) for _ in range(args.count)]
        start.set()
        results = [future.result() for future in futures]

    taken = [body for status, body in results if status == 200]
    errors = [
        {"status": status, "body": body}
        for status, body in results
        if status != 200
    ]

    expected = Counter(
        f"student-{i:03d}" for i in range(args.count)
    )
    actual = Counter(taken)

    duplicates = {
        name: count
        for name, count in actual.items()
        if count > 1
    }

    status, body = post_next()

    report = {
        "sent": args.count,
        "successful": len(taken),
        "duplicate_names": duplicates,
        "missing_names": list((expected - actual).elements()),
        "extra_names": list((actual - expected).elements()),
        "errors": errors,
        "final_next": {"status": status, "body": body},
    }

    report["passed"] = (
        not errors
        and actual == expected
        and (status, body) == (404, "empty")
    )

    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
