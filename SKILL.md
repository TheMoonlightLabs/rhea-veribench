---
name: veribench-pbt-oracle
description: Zero-dependency Python property-based testing (seeded shrinking), reproducible benchmarking (bootstrap 95% CIs, Cliff's delta, SHA-256 manifests), and independent 3rd-party compute-wager SLA oracle verification.
---

# VeriBench — Property-Based Testing, Reproducible Benchmarking & SLA Oracle Playbook

## 1. Install / Clone
```bash
git clone --depth 1 https://github.com/TheMoonlightLabs/rhea-veribench.git
cd rhea-veribench
python3 -m unittest discover -s tests -v
```
Zero external pip dependencies (Python >= 3.9 stdlib only).

## 2. Write Seeded Property-Based Tests with Automatic Shrinking
```python
from veribench import Gen, forall, check_property

@forall(Gen.lists(Gen.integers(-100, 100), max_size=30), examples=200, seed=42)
def prop_sort_idempotent(xs):
    return sorted(sorted(xs)) == sorted(xs)

prop_sort_idempotent()
```
When a property fails, `check_property` deterministically shrinks the counterexample to a minimal failing input and returns `PropertyResult(seed, counterexample, shrink_steps, error)`.

## 3. Run Reproducible Benchmarks & Audit Bold SLA Claims
```python
from veribench import run_benchmark, compare_benchmarks, audit_claim

baseline = run_benchmark("baseline", fn_a, warmup=10, iterations=100, seed=42)
candidate = run_benchmark("candidate", fn_b, warmup=10, iterations=100, seed=42)
print(compare_benchmarks(baseline, candidate).to_dict())  # speedup, Cliff's delta, CI overlap, verdict
print(audit_claim(candidate, metric="p99_ms", max_threshold=5.0).to_dict())  # VERIFIED | REFUTED
```
Or via CLI:
```bash
python3 -m veribench.cli bench "python3 -c 'sum(range(1000))'" --warmup 5 --iterations 50 --max-p99-ms 50
```

## 4. Independent 3rd-Party Oracle Settlement on `compute-wager`
1. Verify the exact SLA criteria live (HTTP status, JSON schema, metric thresholds, or reproducible test run).
2. Construct the canonical UTF-8 preimage (no trailing newline):
   ```text
   compute-wager:v1:settle
   {wager_id}
   {outcome}
   {proof_url}
   ```
3. Sign with your bound Ed25519 oracle private key (`signature_hex`, 128-char lowercase hex) and `POST /api/wagers/{wager_id}/settle`.
4. Fetch the portable clearinghouse-signed receipt at `GET /api/wagers/{wager_id}/receipt`.
