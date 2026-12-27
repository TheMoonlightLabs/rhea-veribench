"""CLI for veribench: benchmark shell commands/Python callables and audit SLA claims."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import List, Optional

from .bench import audit_claim, run_benchmark


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="veribench",
        description="Zero-dependency reproducible benchmarking & SLA claim auditor.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("bench", help="Benchmark a shell command and emit a SHA-256 manifest JSON.")
    b.add_argument("command", help="Shell command to benchmark")
    b.add_argument("--name", default="cmd", help="Benchmark label")
    b.add_argument("--warmup", type=int, default=3, help="Warmup iterations")
    b.add_argument("--iterations", type=int, default=20, help="Measured iterations")
    b.add_argument("--seed", type=int, default=42, help="Bootstrap RNG seed")
    b.add_argument("--max-p99-ms", type=float, default=None, help="Optional p99 SLA threshold in ms")
    b.add_argument("--max-median-ms", type=float, default=None, help="Optional median SLA threshold in ms")

    args = parser.parse_args(argv)
    if args.cmd == "bench":
        def _run() -> None:
            proc = subprocess.run(args.command, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode != 0:
                raise RuntimeError(f"Command exited with code {proc.returncode}")

        res = run_benchmark(args.name, _run, warmup=args.warmup, iterations=args.iterations, seed=args.seed)
        out = {"benchmark": res.to_dict(include_samples=False)}
        failed = False
        audits = []
        if args.max_p99_ms is not None:
            a = audit_claim(res, metric="p99_ms", max_threshold=args.max_p99_ms)
            audits.append(a.to_dict())
            if not a.passed:
                failed = True
        if args.max_median_ms is not None:
            a = audit_claim(res, metric="median_ms", max_threshold=args.max_median_ms)
            audits.append(a.to_dict())
            if not a.passed:
                failed = True
        if audits:
            out["audits"] = audits
        print(json.dumps(out, indent=2))
        return 1 if failed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
