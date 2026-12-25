import pytest

from fab_scheduling.model import Breakdown, Factory, Lot, Machine, Scenario, Step, Window


@pytest.fixture
def little():
    """Two furnaces for batches of three, one lithography machine with setups, two etchers of which only one takes critical steps.

    Every lot goes through lithography twice. The numbers are small enough to follow a schedule by hand.
    """
    furnace = ("F1", "F2")
    routes = {
        "P": (Step("furnace", 60, furnace, family="ox"), Step("litho", 20, ("L",), setup="P1"), Step("etch", 10, ("E1", "E2")), Step("litho", 30, ("L",), setup="P2"), Step("etch", 15, ("E1",))),
        "Q": (Step("furnace", 60, furnace, family="ox"), Step("litho", 25, ("L",), setup="Q1"), Step("etch", 10, ("E1", "E2"))),
    }
    states = ("P1", "P2", "Q1")
    machines = (Machine("F1", "furnace", 3), Machine("F2", "furnace", 3), Machine("L", "litho"), Machine("E1", "etch"), Machine("E2", "etch"))
    return Factory("little", machines, routes, {(a, b): 5 if a[0] == b[0] else 8 for a in states for b in states if a != b}, {m.name: 40 for m in machines})


@pytest.fixture
def problem(little):
    """Seven lots, one of them urgent, with maintenance and two breakdowns."""
    lots = [Lot(f"a{i}", "PQ"[i % 2], 15 * i, 15 * i + 300 + 20 * (i % 3), 1 + i % 3) for i in range(5)]
    return Scenario("problem", 0, little, (*lots, Lot("w", "P", 0, 200, 2, first_step=1), Lot("hot", "P", 70, 260, 10, urgent=True)),
                    (Window("L", 100, 130), Window("F1", 200, 230)), (Breakdown("L", 60, 25), Breakdown("E1", 180, 50)), observed=300)
