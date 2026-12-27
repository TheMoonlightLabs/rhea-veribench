"""Reproducible micro/macro benchmarking with bootstrap 95% CIs, Cliff's delta & SHA-256 manifests."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
import hashlib
import json
import math
import platform
import random
import statistics
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


def percentile(sorted_vals: Sequence[float], p: float) -> float:
    """Linear-interpolated percentile on a non-empty sorted sequence (p in [0, 100])."""
    if not sorted_vals:
        raise ValueError("sorted_vals must be non-empty")
    if p <= 0:
        return float(sorted_vals[0])
    if p >= 100:
        return float(sorted_vals[-1])
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def bootstrap_ci(
    samples: Sequence[float],
    stat_fn: Callable[[Sequence[float]], float] = statistics.median,
    resamples: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> Tuple[float, float]:
    """Deterministic percentile bootstrap confidence interval."""
    if not samples:
        raise ValueError("samples must be non-empty")
    if len(samples) == 1:
        v = float(stat_fn(samples))
        return (v, v)
    rng = random.Random(seed)
    n = len(samples)
    stats: List[float] = []
    for _ in range(resamples):
        draw = [samples[rng.randrange(n)] for _ in range(n)]
        stats.append(float(stat_fn(draw)))
    stats.sort()
    alpha = (1.0 - confidence) / 2.0
    return (percentile(stats, alpha * 100.0), percentile(stats, (1.0 - alpha) * 100.0))


def cliffs_delta(a: Sequence[float], b: Sequence[float]) -> Tuple[float, str]:
    """Non-parametric effect size: P(a > b) - P(a < b) in [-1, 1].

    Uses C-accelerated binary search (bisect_left/bisect_right) on sorted(b)
    for O((N + M) log M) complexity instead of O(N * M).
    """
    if not a or not b:
        raise ValueError("Both sample sequences must be non-empty")
    sb = sorted(b)
    m = len(sb)
    more = 0
    less = 0
    for x in a:
        more += bisect_left(sb, x)
        less += m - bisect_right(sb, x)
    delta = (more - less) / (len(a) * m)
    ad = abs(delta)
    if ad < 0.147:
        mag = "negligible"
    elif ad < 0.33:
        mag = "small"
    elif ad < 0.474:
        mag = "medium"
    else:
        mag = "large"
    return delta, mag


def canonical_sha256(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass
class BenchmarkManifest:
    python_version: str
    platform: str
    machine: str
    warmup: int
    iterations: int
    seed: int

    @staticmethod
    def capture(warmup: int, iterations: int, seed: int) -> "BenchmarkManifest":
        return BenchmarkManifest(
            python_version=sys.version.split()[0],
            platform=platform.system(),
            machine=platform.machine(),
            warmup=warmup,
            iterations=iterations,
            seed=seed,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "python_version": self.python_version,
            "platform": self.platform,
            "machine": self.machine,
            "warmup": self.warmup,
            "iterations": self.iterations,
            "seed": self.seed,
        }


@dataclass
class BenchmarkResult:
    name: str
    samples_ms: List[float]
    mean_ms: float
    median_ms: float
    p95_ms: float
    p99_ms: float
    min_ms: float
    max_ms: float
    ci95_median_ms: Tuple[float, float]
    manifest: BenchmarkManifest
    manifest_sha256: str = ""

    def to_dict(self, include_samples: bool = False) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "name": self.name,
            "n": len(self.samples_ms),
            "mean_ms": round(self.mean_ms, 6),
            "median_ms": round(self.median_ms, 6),
            "p95_ms": round(self.p95_ms, 6),
            "p99_ms": round(self.p99_ms, 6),
            "min_ms": round(self.min_ms, 6),
            "max_ms": round(self.max_ms, 6),
            "ci95_median_ms": [round(self.ci95_median_ms[0], 6), round(self.ci95_median_ms[1], 6)],
            "manifest": self.manifest.to_dict(),
            "manifest_sha256": self.manifest_sha256,
        }
        if include_samples:
            d["samples_ms"] = [round(x, 6) for x in self.samples_ms]
        return d


@dataclass
class ComparisonResult:
    baseline_name: str
    candidate_name: str
    speedup_median: float
    cliffs_delta: float
    effect_magnitude: str
    ci_overlaps: bool
    verdict: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "baseline": self.baseline_name,
            "candidate": self.candidate_name,
            "speedup_median": round(self.speedup_median, 4),
            "cliffs_delta": round(self.cliffs_delta, 4),
            "effect_magnitude": self.effect_magnitude,
            "ci_overlaps": self.ci_overlaps,
            "verdict": self.verdict,
        }


@dataclass
class ClaimAuditResult:
    claim: str
    metric: str
    threshold: float
    observed: float
    ci95: Tuple[float, float]
    passed: bool
    verdict: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim": self.claim,
            "metric": self.metric,
            "threshold": self.threshold,
            "observed": round(self.observed, 6),
            "ci95": [round(self.ci95[0], 6), round(self.ci95[1], 6)],
            "passed": self.passed,
            "verdict": self.verdict,
        }


def run_benchmark(
    name: str,
    fn: Callable[[], Any],
    *,
    warmup: int = 10,
    iterations: int = 100,
    seed: int = 42,
    bootstrap_resamples: int = 1000,
) -> BenchmarkResult:
    """Run a reproducible benchmark with warmup, percentiles, bootstrap 95% CI & SHA-256 manifest."""
    if iterations <= 0:
        raise ValueError("iterations must be > 0")
    if warmup < 0:
        raise ValueError("warmup must be >= 0")
    for _ in range(warmup):
        fn()
    samples_ms: List[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter_ns()
        fn()
        t1 = time.perf_counter_ns()
        samples_ms.append((t1 - t0) / 1_000_000.0)
    s = sorted(samples_ms)
    med = percentile(s, 50.0)
    ci95 = bootstrap_ci(samples_ms, statistics.median, resamples=bootstrap_resamples, seed=seed)
    manifest = BenchmarkManifest.capture(warmup=warmup, iterations=iterations, seed=seed)
    res = BenchmarkResult(
        name=name,
        samples_ms=samples_ms,
        mean_ms=statistics.fmean(samples_ms),
        median_ms=med,
        p95_ms=percentile(s, 95.0),
        p99_ms=percentile(s, 99.0),
        min_ms=s[0],
        max_ms=s[-1],
        ci95_median_ms=ci95,
        manifest=manifest,
    )
    res.manifest_sha256 = canonical_sha256(res.to_dict(include_samples=False))
    return res


def compare_benchmarks(baseline: BenchmarkResult, candidate: BenchmarkResult) -> ComparisonResult:
    """Statistically compare candidate vs baseline using Cliff's delta and bootstrap 95% CI overlap."""
    speedup = (baseline.median_ms / candidate.median_ms) if candidate.median_ms > 0 else float("inf")
    delta, mag = cliffs_delta(baseline.samples_ms, candidate.samples_ms)
    b_lo, b_hi = baseline.ci95_median_ms
    c_lo, c_hi = candidate.ci95_median_ms
    overlaps = not (c_hi < b_lo or b_hi < c_lo)
    if not overlaps and delta > 0.147:
        verdict = "FASTER"
    elif not overlaps and delta < -0.147:
        verdict = "SLOWER"
    else:
        verdict = "INCONCLUSIVE"
    return ComparisonResult(
        baseline_name=baseline.name,
        candidate_name=candidate.name,
        speedup_median=speedup,
        cliffs_delta=delta,
        effect_magnitude=mag,
        ci_overlaps=overlaps,
        verdict=verdict,
    )


def audit_claim(
    result: BenchmarkResult,
    *,
    metric: str = "p99_ms",
    max_threshold: float,
    claim: Optional[str] = None,
) -> ClaimAuditResult:
    """Audit a concrete latency/SLA claim (e.g., p99_ms <= 5.0) against a BenchmarkResult."""
    metric_map = {
        "mean_ms": result.mean_ms,
        "median_ms": result.median_ms,
        "p95_ms": result.p95_ms,
        "p99_ms": result.p99_ms,
        "max_ms": result.max_ms,
    }
    if metric not in metric_map:
        raise ValueError(f"Unsupported metric: {metric}")
    observed = metric_map[metric]
    passed = observed <= max_threshold
    label = claim or f"{result.name}: {metric} <= {max_threshold}ms"
    verdict = "VERIFIED" if passed else "REFUTED"
    return ClaimAuditResult(
        claim=label,
        metric=metric,
        threshold=max_threshold,
        observed=observed,
        ci95=result.ci95_median_ms,
        passed=passed,
        verdict=verdict,
    )
