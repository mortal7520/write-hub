"""Compare complete RTM audit reports across checkouts on the same machine."""

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--requirements", type=int, default=4096)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if args.trials < 1 or args.requirements < 1:
        parser.error("Choose positive trial and requirement counts.")
    sys.path.insert(0, str(args.repo.resolve()))
    from writehub.plugins.manuscript_engine import audit_manuscript_project

    files = {"SPEC.md": "\n".join(f"REQ-{i:05} shall be covered." for i in range(args.requirements))}
    for chapter in range(16):
        files[f"chapters/{chapter}.md"] = "\n".join(
            f"Trace req-{i:05} in the verification procedure." for i in range(chapter, args.requirements, 16)
        )
    times = []
    digests = set()
    for _ in range(args.trials):
        start = time.perf_counter()
        report = audit_manuscript_project(files=files)
        times.append(time.perf_counter() - start)
        if report["rtm"]["covered_count"] != args.requirements:
            raise ValueError("Incomplete requirement coverage")
        digests.add(hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest())
    if len(digests) != 1:
        raise ValueError("Report changed between trials")
    print(json.dumps({"requirements": args.requirements, "seconds": times,
                      "median_seconds": statistics.median(times), "report_sha256": digests.pop()}, indent=2))


if __name__ == "__main__":
    main()
