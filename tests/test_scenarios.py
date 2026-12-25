import hashlib
import re
from dataclasses import replace

import pytest

from fab_scheduling import minifab
from fab_scheduling.model import RESTART
from fab_scheduling.scenarios import FACTORIES, KINDS, MIX, Case, Numbers, loads, maintenance_plan, make, synthetic_factory


def test_the_mini_fab_has_the_numbers_of_the_source():
    f = minifab.factory()
    assert [(s.machines, s.minutes) for s in f.routes["Pa"]] == [(("A", "B"), 285), (("C", "D"), 60), (("E",), 75), (("C", "D"), 80), (("A", "B"), 315), (("E",), 30)]
    assert {m.name: m.batch for m in f.machines} == {"A": 3, "B": 3, "C": 1, "D": 1, "E": 1}
    assert (f.setup_minutes("3/Pa", "6/Pa"), f.setup_minutes("3/Pa", "3/Pb"), f.setup_minutes("6/Pb", "3/Pa")) == (10, 5, 12)
    first, fifth = ([f.routes[p][i].family for p in ("Pa", "Pb")] for i in (0, 4))
    assert first[0] == first[1] and fifth[0] != fifth[1]  # step 1 may mix products, step 5 may not
    week = {m: 7 * minifab.DAY / every * minutes for m, (_, every, minutes) in minifab.MAINTENANCE.items()}
    assert week == {"A": 7 * 75, "B": 7 * 75, "C": 14 * 120, "D": 14 * 120, "E": 14 * 30}
    found = loads(f, {p: n / 81 for p, n in minifab.STARTS.items()}, 7 * minifab.DAY / 84)
    assert {k: round(v, 2) for k, v in found.items()} == {"diffusion": 0.88, "implantation": 0.70, "lithography": 0.91}  # by hand: 8400/9555, 5880/8400, 8820/9660


def test_the_invented_fab_is_reentrant_and_has_restricted_machines():
    f = synthetic_factory()
    assert {p: [s.group for s in r].count("lithography") for p, r in f.routes.items()} == {"logic": 3, "memory": 3, "sensor": 2} and len(f.machines) == 14
    assert {s.machines for r in f.routes.values() for s in r if s.group == "lithography"} == {("LI1", "LI2", "LI3"), ("LI1", "LI2")}
    assert set(MIX) == set(f.routes) and sum(MIX.values()) == pytest.approx(1)


@pytest.mark.parametrize("factory", FACTORIES)
def test_the_same_seed_gives_the_same_lots_in_every_kind_of_disruption(factory):
    calm, broken, urgent, both = (make(Case(factory, kind, 30, 1001)) for kind in ("normal", "breakdowns", "urgent", "combined"))
    ordinary = [tuple(lot for lot in s.lots if not lot.urgent) for s in (calm, broken, urgent, both)]
    assert ordinary[0] == ordinary[1] == ordinary[2] == ordinary[3] and not calm.breakdowns and calm.lots == ordinary[0]
    assert urgent.lots == both.lots and len(urgent.lots) > 30 and broken.breakdowns == both.breakdowns != ()
    assert {s.observed for s in (calm, broken, urgent, both)} == {max(lot.release for lot in calm.lots)}
    assert make(Case(factory, "normal", 30, 1002)).lots != calm.lots


@pytest.mark.parametrize("factory", FACTORIES)
@pytest.mark.parametrize("kind", KINDS)
def test_every_scenario_is_possible_and_reproducible(factory, kind):
    s = make(Case(factory, kind, 25, 7))
    assert s == make(Case(factory, kind, 25, 7)) and len([lot for lot in s.lots if not lot.urgent]) == 25
    assert sum(lot.first_step > 0 or lot.release == 0 for lot in s.lots) >= 12 and s.limit > 5 * s.observed
    plan = maintenance_plan(s.factory)
    machines = {m.group: [n.name for n in s.factory.machines if n.group == m.group] for m in s.factory.machines}
    for names in machines.values():  # never two of a group at the same time
        spans = sorted((w.start, w.end) for w in s.maintenance if w.machine in names)
        assert all(b[0] >= a[1] for a, b in zip(spans, spans[1:]))
    assert set(plan) >= {m.name for m in s.factory.machines}


def test_settings_for_sensitivity_change_what_they_should():
    usual = Case("synthetic", "combined", 20, 3)
    s = make(usual)
    tight, often, again = make(replace(usual, tightness=0.8)), make(replace(usual, trouble=2.0)), make(replace(usual, interruption=RESTART))
    assert all(a.due < b.due and a.release == b.release for a, b in zip(tight.lots, s.lots) if not a.urgent)
    assert len(often.breakdowns) > 1.5 * len(s.breakdowns) and again.interruption == RESTART and again.breakdowns == s.breakdowns
    assert make(replace(usual, load=0.5)).observed > 1.4 * s.observed
    assert usual.name == "synthetic-combined-20-3" and replace(usual, tightness=0.8, interruption=RESTART).name == "synthetic-combined-20-3-due0.8-restart"


def test_impossible_cases_are_refused():
    for case in (Case("real", "normal", 5, 0), Case("synthetic", "calm", 5, 0), Case("synthetic", "normal", 0, 0)):
        with pytest.raises(ValueError):
            make(case)


def test_random_numbers_do_not_depend_on_the_computer():
    """The published schedules belong to exactly these problems. CI checks this on Linux and on macOS."""
    assert [Numbers(1, "a").whole(0, 999) for _ in range(2)] == [Numbers(1, "a").whole(0, 999)] * 2
    text = repr([(make(Case(f, "combined", 20, 1)).lots, make(Case(f, "combined", 20, 1)).breakdowns) for f in FACTORIES])
    text = re.sub(r", inside=(True|False)", "", text)  # the field is younger than the checksum
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "d3fa40bc5a23993e"
