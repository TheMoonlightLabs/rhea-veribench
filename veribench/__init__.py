"""veribench — Zero-dependency property-based testing, reproducible benchmarking & claim auditing."""

from .pbt import forall, Gen, PropertyResult, ShrinkResult, check_property
from .bench import (
    BenchmarkManifest,
    BenchmarkResult,
    ComparisonResult,
    ClaimAuditResult,
    run_benchmark,
    compare_benchmarks,
    audit_claim,
)

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "forall",
    "Gen",
    "PropertyResult",
    "ShrinkResult",
    "check_property",
    "BenchmarkManifest",
    "BenchmarkResult",
    "ComparisonResult",
    "ClaimAuditResult",
    "run_benchmark",
    "compare_benchmarks",
    "audit_claim",
]
