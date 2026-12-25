import pytest

from fab_scheduling.model import Breakdown, Factory, Lot, Machine, Scenario, Step, Window, unavailable

LITHO, FURNACE = Machine("L", "litho"), Machine("F", "furnace", 3)


@pytest.mark.parametrize("route, message", [
    ((), "no steps"),
    ((Step("litho", 0, ("L",)),), "one minute"),
    ((Step("litho", 5, ()),), "one machine"),
    ((Step("litho", 5, ("X",)),), "X is not a machine"),
    ((Step("furnace", 5, ("L",)),), "L is not a machine of the group furnace"),
    ((Step("litho", 5, ("L",), family="a"),), "family"),
    ((Step("furnace", 5, ("F",)),), "family"),
    ((Step("furnace", 5, ("F",), family="a", setup="s"),), "not supported"),
    ((Step("litho", 5, ("L",), setup="a"), Step("litho", 5, ("L",))), "with and without a setup state"),
    ((Step("furnace", 5, ("F",), family="a"), Step("furnace", 6, ("F",), family="a")), "same time"),
])
def test_an_impossible_factory_is_refused(route, message):
    with pytest.raises(ValueError, match=message):
        Factory("wrong", (LITHO, FURNACE), {"P": route})


def test_setups_depend_on_the_order(little):
    assert [little.setup_minutes(*pair) for pair in (("", "P1"), ("P1", "P1"), ("P1", "P2"), ("P1", "Q1"), ("P1", ""))] == [0, 0, 5, 8, 0]


@pytest.mark.parametrize("change", [
    {"lots": (Lot("a", "P", 0, 9), Lot("a", "P", 0, 9))}, {"lots": (Lot("a", "X", 0, 9),)}, {"lots": (Lot("a", "P", 0, 9, first_step=5),)}, {"lots": (Lot("a", "P", -1, 9),)}, {"lots": (Lot("a", "P", 0, 9, 0),)},
    {"maintenance": (Window("L", 5, 5),)}, {"maintenance": (Window("L", 5, 9), Window("L", 8, 12))}, {"breakdowns": (Breakdown("X", 5, 5),)}, {"interruption": "forget"},
])
def test_an_impossible_scenario_is_refused(little, change):
    with pytest.raises(ValueError):
        Scenario("wrong", 0, little, **{"lots": (Lot("a", "P", 0, 9),), **change})


def test_overlapping_times_are_joined():
    assert unavailable([(5, 9), (1, 3), (8, 12), (12, 13), (20, 21)]) == [(1, 3), (5, 13), (20, 21)]
