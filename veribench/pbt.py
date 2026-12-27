"""Seeded, deterministic property-based testing with automatic shrinking (zero dependencies)."""

from __future__ import annotations

import math
import random
import string
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Generic, List, Optional, Sequence, Tuple, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class ShrinkResult:
    original: Any
    shrunk: Any
    steps: int


@dataclass
class PropertyResult:
    name: str
    passed: bool
    seed: int
    examples_run: int
    counterexample: Optional[Any] = None
    original_counterexample: Optional[Any] = None
    shrink_steps: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "seed": self.seed,
            "examples_run": self.examples_run,
            "counterexample": repr(self.counterexample) if not self.passed else None,
            "original_counterexample": repr(self.original_counterexample) if not self.passed else None,
            "shrink_steps": self.shrink_steps,
            "error": self.error,
        }


class Generator(Generic[T]):
    """Composable value generator with deterministic shrinking."""

    def __init__(
        self,
        draw: Callable[[random.Random], T],
        shrink: Optional[Callable[[T], List[T]]] = None,
    ) -> None:
        self._draw = draw
        self._shrink = shrink or (lambda _v: [])

    def sample(self, rng: random.Random) -> T:
        return self._draw(rng)

    def shrink(self, value: T) -> List[T]:
        return self._shrink(value)

    def map(self, fn: Callable[[T], Any]) -> "Generator[Any]":
        return Generator(lambda rng: fn(self._draw(rng)))

    def filter(self, pred: Callable[[T], bool], max_tries: int = 100) -> "Generator[T]":
        def _draw(rng: random.Random) -> T:
            for _ in range(max_tries):
                v = self._draw(rng)
                if pred(v):
                    return v
            raise RuntimeError(f"Generator.filter failed to find matching value in {max_tries} tries")

        def _shrink(val: T) -> List[T]:
            return [c for c in self._shrink(val) if pred(c)]

        return Generator(_draw, _shrink)


def _shrink_int(n: int, lo: int, hi: int) -> List[int]:
    if n == 0 or (lo > 0 and n == lo) or (hi < 0 and n == hi):
        return []
    target = 0 if lo <= 0 <= hi else (lo if lo > 0 else hi)
    candidates: List[int] = []
    if target != n:
        candidates.append(target)
    diff = n - target
    while abs(diff) > 1:
        diff = int(diff / 2)
        c = target + diff
        if lo <= c <= hi and c != n and c not in candidates:
            candidates.append(c)
    step = -1 if n > target else 1
    adj = n + step
    if lo <= adj <= hi and adj not in candidates:
        candidates.append(adj)
    return candidates


def _shrink_float(x: float, lo: float, hi: float) -> List[float]:
    if math.isnan(x) or math.isinf(x):
        return [0.0] if lo <= 0.0 <= hi else [lo]
    target = 0.0 if lo <= 0.0 <= hi else (lo if lo > 0 else hi)
    if abs(x - target) < 1e-12:
        return []
    cands = [target, target + (x - target) * 0.5, round(x, 2), float(int(x))]
    return [c for c in cands if lo <= c <= hi and c != x]


class Gen:
    """Built-in generators for property-based testing."""

    @staticmethod
    def integers(min_value: int = -1000, max_value: int = 1000) -> Generator[int]:
        if min_value > max_value:
            raise ValueError("min_value must be <= max_value")
        return Generator(
            draw=lambda rng: rng.randint(min_value, max_value),
            shrink=lambda n: _shrink_int(n, min_value, max_value),
        )

    @staticmethod
    def floats(min_value: float = -1000.0, max_value: float = 1000.0) -> Generator[float]:
        if min_value > max_value:
            raise ValueError("min_value must be <= max_value")
        return Generator(
            draw=lambda rng: rng.uniform(min_value, max_value),
            shrink=lambda x: _shrink_float(x, min_value, max_value),
        )

    @staticmethod
    def booleans() -> Generator[bool]:
        return Generator(
            draw=lambda rng: rng.choice([False, True]),
            shrink=lambda b: [False] if b else [],
        )

    @staticmethod
    def text(
        min_size: int = 0,
        max_size: int = 32,
        alphabet: str = string.ascii_letters + string.digits + "_- ",
    ) -> Generator[str]:
        def _draw(rng: random.Random) -> str:
            n = rng.randint(min_size, max_size)
            return "".join(rng.choice(alphabet) for _ in range(n))

        def _shrink(s: str) -> List[str]:
            if len(s) <= min_size:
                return []
            cands = []
            if min_size == 0:
                cands.append("")
            half = max(min_size, len(s) // 2)
            if half < len(s):
                cands.append(s[:half])
                cands.append(s[len(s) - half :])
            if len(s) - 1 >= min_size:
                cands.append(s[:-1])
            return list(dict.fromkeys(cands))

        return Generator(_draw, _shrink)

    @staticmethod
    def lists(
        elem_gen: Generator[T],
        min_size: int = 0,
        max_size: int = 30,
    ) -> Generator[List[T]]:
        def _draw(rng: random.Random) -> List[T]:
            n = rng.randint(min_size, max_size)
            return [elem_gen.sample(rng) for _ in range(n)]

        def _shrink(lst: List[T]) -> List[List[T]]:
            cands: List[List[T]] = []
            if len(lst) > min_size:
                if min_size == 0:
                    cands.append([])
                half = max(min_size, len(lst) // 2)
                if half < len(lst):
                    cands.append(lst[:half])
                    cands.append(lst[len(lst) - half :])
                for i in range(len(lst)):
                    cands.append(lst[:i] + lst[i + 1 :])
            for i, item in enumerate(lst):
                for s_item in elem_gen.shrink(item)[:2]:
                    copy = list(lst)
                    copy[i] = s_item
                    cands.append(copy)
            return cands

        return Generator(_draw, _shrink)

    @staticmethod
    def one_of(choices: Sequence[T]) -> Generator[T]:
        if not choices:
            raise ValueError("choices must be non-empty")
        return Generator(
            draw=lambda rng: rng.choice(choices),
            shrink=lambda v: [choices[0]] if v != choices[0] else [],
        )

    @staticmethod
    def dicts(schema: Dict[str, Generator[Any]]) -> Generator[Dict[str, Any]]:
        keys = list(schema.keys())

        def _draw(rng: random.Random) -> Dict[str, Any]:
            return {k: schema[k].sample(rng) for k in keys}

        def _shrink(d: Dict[str, Any]) -> List[Dict[str, Any]]:
            cands: List[Dict[str, Any]] = []
            for k in keys:
                for s_val in schema[k].shrink(d[k])[:3]:
                    copy = dict(d)
                    copy[k] = s_val
                    cands.append(copy)
            return cands

        return Generator(_draw, _shrink)


def _fails(prop: Callable[..., Any], args: Tuple[Any, ...]) -> Tuple[bool, Optional[str]]:
    try:
        res = prop(*args)
        if res is False:
            return True, "Property returned False"
        return False, None
    except Exception as exc:
        return True, f"{type(exc).__name__}: {exc}"


def check_property(
    prop: Callable[..., Any],
    *generators: Generator[Any],
    examples: int = 200,
    seed: int = 42,
    max_shrink_steps: int = 60,
    name: Optional[str] = None,
) -> PropertyResult:
    """Run a seeded property-based test and shrink any counterexample."""
    rng = random.Random(seed)
    prop_name = name or getattr(prop, "__name__", "<property>")
    for i in range(1, examples + 1):
        sample = tuple(g.sample(rng) for g in generators)
        failed, err = _fails(prop, sample)
        if failed:
            orig = sample if len(sample) > 1 else sample[0]
            curr = sample
            curr_err = err
            steps = 0
            while steps < max_shrink_steps:
                improved = False
                for idx, gen in enumerate(generators):
                    for cand_val in gen.shrink(curr[idx]):
                        cand = curr[:idx] + (cand_val,) + curr[idx + 1 :]
                        c_failed, c_err = _fails(prop, cand)
                        if c_failed:
                            curr = cand
                            curr_err = c_err
                            steps += 1
                            improved = True
                            break
                    if improved:
                        break
                if not improved:
                    break
            shrunk = curr if len(curr) > 1 else curr[0]
            return PropertyResult(
                name=prop_name,
                passed=False,
                seed=seed,
                examples_run=i,
                counterexample=shrunk,
                original_counterexample=orig,
                shrink_steps=steps,
                error=curr_err,
            )
    return PropertyResult(name=prop_name, passed=True, seed=seed, examples_run=examples)


def forall(
    *generators: Generator[Any],
    examples: int = 200,
    seed: int = 42,
    max_shrink_steps: int = 60,
) -> Callable[[Callable[..., Any]], Callable[[], PropertyResult]]:
    """Decorator to bind generators to a property function (raises AssertionError on failure)."""

    def decorator(fn: Callable[..., Any]) -> Callable[[], PropertyResult]:
        def wrapper() -> PropertyResult:
            res = check_property(
                fn,
                *generators,
                examples=examples,
                seed=seed,
                max_shrink_steps=max_shrink_steps,
                name=fn.__name__,
            )
            if not res.passed:
                raise AssertionError(
                    f"Property '{res.name}' failed on seed={res.seed} "
                    f"(shrunk in {res.shrink_steps} steps): "
                    f"counterexample={res.counterexample!r} | {res.error}"
                )
            return res

        wrapper.__name__ = fn.__name__
        return wrapper

    return decorator
