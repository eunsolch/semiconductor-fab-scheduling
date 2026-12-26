"""Paired comparison of two methods on the same problems, as described in docs/protocol.md."""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

SMALLEST_EFFECT = 0.05  # a smaller change of the mean is not called better or worse


# _beta is an ALTERED version, in Python, of incbeta.c (https://github.com/codeplea/incbeta). It is not the original software. The original notice:
#
# zlib License
#
# Regularized Incomplete Beta Function
#
# Copyright (c) 2016, 2017 Lewis Van Winkle
# http://CodePlea.com
#
# This software is provided 'as-is', without any express or implied
# warranty. In no event will the authors be held liable for any damages
# arising from the use of this software.
#
# Permission is granted to anyone to use this software for any purpose,
# including commercial applications, and to alter it and redistribute it
# freely, subject to the following restrictions:
#
# 1. The origin of this software must not be misrepresented; you must not
#    claim that you wrote the original software. If you use this software
#    in a product, an acknowledgement in the product documentation would be
#    appreciated but is not required.
# 2. Altered source versions must be plainly marked as such, and must not be
#    misrepresented as being the original software.
# 3. This notice may not be removed or altered from any source distribution.
def _beta(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function, by the continued fraction of Lentz."""
    if x <= 0 or x >= 1:
        return float(x >= 1)
    if x > (a + 1) / (a + b + 2):
        return 1 - _beta(b, a, 1 - x)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)) / a
    tiny, c, d, value = 1e-300, 1.0, 0.0, 1.0
    for i in range(400):
        m = i // 2
        term = 1.0 if i == 0 else m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)) if i % 2 == 0 else -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1 / (1 + term * d or tiny)
        c = 1 + term / c or tiny
        value *= c * d
        if i and abs(c * d - 1) < 1e-14:
            break
    return front * (value - 1)


def t_quantile(probability: float, freedom: int) -> float:
    """The value that Student's t with ``freedom`` degrees of freedom stays below with this probability (above one half)."""
    def below(t: float) -> float:
        return 1 - _beta(freedom / 2, 0.5, freedom / (freedom + t * t)) / 2

    low, high = 0.0, 1.0
    while below(high) < probability:
        high *= 2
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if below(middle) < probability else (low, middle)
    return (low + high) / 2


@dataclass(frozen=True)
class Comparison:
    """``difference`` is new minus old, for each pair. Below 0 means that the new method is lower."""

    pairs: int
    old: float
    new: float
    difference: float
    low: float
    high: float
    lower: int  # pairs in which the new method is lower
    higher: int
    confidence: float

    @property
    def change(self) -> float | None:
        """Relative change of the mean. None if the old mean is 0."""
        return self.difference / self.old if self.old else None

    @property
    def verdict(self) -> str:
        """For measures of which less is better.

        "equal" means that the whole interval lies within 5% of the old mean. "not decided" means that 20 or so problems are too few
        to tell, and not that there is no difference.
        """
        small = SMALLEST_EFFECT * self.old
        if self.high < 0 and self.difference < -small:
            return "better"
        if self.low > 0 and self.difference > small:
            return "worse"
        return "equal within 5%" if -small <= self.low and self.high <= small else "not decided"


def compare(old: Sequence[float], new: Sequence[float], confidence: float = 0.95) -> Comparison:
    if len(old) != len(new) or len(old) < 2:
        raise ValueError("at least two pairs are needed, and one value of each method for every pair")
    n, differences = len(old), [b - a for a, b in zip(old, new)]
    mean = sum(differences) / n
    spread = math.sqrt(sum((d - mean) ** 2 for d in differences) / (n - 1))
    half = t_quantile(1 - (1 - confidence) / 2, n - 1) * spread / math.sqrt(n)
    return Comparison(n, sum(old) / n, sum(new) / n, mean, mean - half, mean + half, sum(d < 0 for d in differences), sum(d > 0 for d in differences), confidence)


def sign_test(old: Sequence[int], new: Sequence[int]) -> float:
    """If the method made no difference, each paired difference could as well have the other sign. This is the share of all
    combinations of signs whose sum is at least as far from 0 as the real one. It needs no normal distribution. Only whole numbers.
    """
    differences = [b - a for a, b in zip(old, new, strict=True)]
    halves = []
    for part in (differences[::2], differences[1::2]):  # all sums of each half, so that 20 pairs need 2 x 1,024 and not a million
        sums = [0]
        for d in part:
            sums = [s + d for s in sums] + [s - d for s in sums]
        halves.append(sorted(sums))
    far = abs(sum(differences))
    near = sum(bisect_left(halves[1], far - s) - bisect_right(halves[1], -far - s) for s in halves[0]) if far else 0
    return 1 - near / 2 ** len(differences)
