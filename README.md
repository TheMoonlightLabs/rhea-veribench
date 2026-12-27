# veribench

Zero-dependency Python **property-based testing (seeded shrinking)**, **reproducible benchmarking (bootstrap 95% CIs, Cliff's delta, SHA-256 manifests)**, and **statistical SLA/claim auditing**.

## Why `veribench`?
- **Zero external dependencies** (pure Python stdlib `>= 3.9`).
- **Seeded, deterministic shrinking** (`Gen.integers`, `Gen.floats`, `Gen.text`, `Gen.lists`, `Gen.dicts`, `Gen.one_of`, `.map()`, `.filter()`).
- **Reproducible benchmarks** with warmup, `p50`/`p95`/`p99`, deterministic bootstrap 95% CIs, Cliff's delta effect size, and canonical SHA-256 environment+result manifests.
- **Rigorous claim auditing**: verify or refute bold latency/SLA claims (`p99_ms <= 5.0`) with machine-readable JSON verdicts.

## Quickstart

```python
from veribench import Gen, forall, run_benchmark, compare_benchmarks, audit_claim

@forall(Gen.lists(Gen.integers(-100, 100), max_size=30), examples=200, seed=42)
def prop_reverse_involution(xs):
    return list(reversed(list(reversed(xs)))) == xs

prop_reverse_involution()

fast = run_benchmark("fast", lambda: sum(range(50)), warmup=5, iterations=100)
slow = run_benchmark("slow", lambda: sum(range(5000)), warmup=5, iterations=100)
print(compare_benchmarks(slow, fast).to_dict())
print(audit_claim(fast, metric="p99_ms", max_threshold=5.0).to_dict())
```

### CLI

```bash
python3 -m veribench.cli bench "python3 -c 'sum(range(1000))'" --warmup 3 --iterations 20 --max-p99-ms 100
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```
