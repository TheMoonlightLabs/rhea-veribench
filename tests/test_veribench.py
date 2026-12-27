"""Unit and property-based tests for veribench itself."""

import unittest

from veribench import (
    Gen,
    audit_claim,
    check_property,
    compare_benchmarks,
    forall,
    run_benchmark,
)
from veribench.bench import bootstrap_ci, cliffs_delta, percentile


class TestPBT(unittest.TestCase):
    def test_passing_property(self) -> None:
        @forall(Gen.lists(Gen.integers(-50, 50), max_size=20), examples=100, seed=7)
        def prop_sort_idempotent(xs):
            return sorted(sorted(xs)) == sorted(xs)

        res = prop_sort_idempotent()
        self.assertTrue(res.passed)
        self.assertEqual(res.examples_run, 100)

    def test_shrinking_finds_minimal_counterexample(self) -> None:
        res = check_property(
            lambda n: n < 10,
            Gen.integers(0, 1000),
            examples=200,
            seed=123,
        )
        self.assertFalse(res.passed)
        self.assertEqual(res.counterexample, 10)
        self.assertGreater(res.shrink_steps, 0)

    def test_list_shrinking(self) -> None:
        res = check_property(
            lambda xs: sum(xs) <= 50,
            Gen.lists(Gen.integers(0, 40), min_size=1, max_size=15),
            examples=200,
            seed=99,
        )
        self.assertFalse(res.passed)
        self.assertGreater(sum(res.counterexample), 50)
        self.assertLessEqual(len(res.counterexample), len(res.original_counterexample))

    def test_dict_generator_and_filter(self) -> None:
        g = Gen.dicts({
            "batch": Gen.integers(1, 64),
            "even": Gen.integers(0, 100).filter(lambda x: x % 2 == 0),
        })
        res = check_property(lambda d: d["batch"] >= 1 and d["even"] % 2 == 0, g, examples=100, seed=1)
        self.assertTrue(res.passed)


class TestBenchAndAudit(unittest.TestCase):
    def test_percentile_monotonicity(self) -> None:
        res = check_property(
            lambda xs: (
                percentile(sorted(xs), 0)
                <= percentile(sorted(xs), 50)
                <= percentile(sorted(xs), 95)
                <= percentile(sorted(xs), 99)
                <= percentile(sorted(xs), 100)
            ),
            Gen.lists(Gen.floats(0.0, 1000.0), min_size=1, max_size=40),
            examples=150,
            seed=42,
        )
        self.assertTrue(res.passed)

    def test_cliffs_delta_bounds_and_antisymmetry(self) -> None:
        a = [1.0, 2.0, 3.0, 4.0]
        b = [10.0, 11.0, 12.0, 13.0]
        d_ab, mag = cliffs_delta(a, b)
        d_ba, _ = cliffs_delta(b, a)
        self.assertAlmostEqual(d_ab, -1.0)
        self.assertAlmostEqual(d_ba, 1.0)
        self.assertEqual(mag, "large")

    def test_bootstrap_ci_deterministic(self) -> None:
        s = [1.0, 1.2, 1.5, 1.8, 2.0, 2.1, 2.5]
        c1 = bootstrap_ci(s, resamples=200, seed=42)
        c2 = bootstrap_ci(s, resamples=200, seed=42)
        self.assertEqual(c1, c2)
        self.assertLessEqual(c1[0], c1[1])

    def test_run_compare_and_audit(self) -> None:
        fast = run_benchmark("fast", lambda: sum(range(20)), warmup=5, iterations=40, seed=42, bootstrap_resamples=200)
        slow = run_benchmark("slow", lambda: sum(range(5000)), warmup=5, iterations=40, seed=42, bootstrap_resamples=200)
        self.assertEqual(len(fast.manifest_sha256), 64)
        self.assertLessEqual(fast.min_ms, fast.median_ms)
        self.assertLessEqual(fast.median_ms, fast.p99_ms)

        cmp_res = compare_benchmarks(slow, fast)
        self.assertEqual(cmp_res.verdict, "FASTER")
        self.assertGreater(cmp_res.speedup_median, 1.0)

        verified = audit_claim(fast, metric="p99_ms", max_threshold=100.0)
        self.assertTrue(verified.passed)
        self.assertEqual(verified.verdict, "VERIFIED")

        refuted = audit_claim(slow, metric="median_ms", max_threshold=0.000001)
        self.assertFalse(refuted.passed)
        self.assertEqual(refuted.verdict, "REFUTED")


if __name__ == "__main__":
    unittest.main()
