"""An adaptation of Intel's Mini-Fab: five machines, six steps, three groups that every lot visits twice.

The numbers are those of the slides "Modeling and Control of Reentrant Flows" by K. Tsakalis and others (Arizona State University),
which cite K. Kempf, "Detailed description of a Two-Product, Five-Machine, Six-Step Re-entrant Semiconductor Manufacturing System",
Intel, 1994. docs/model.md lists what was kept, what was simplified, and what was left out. This is not the original benchmark.
"""
from __future__ import annotations

from .model import Factory, Machine, Step

# Processing, loading and unloading in minutes. The machine is occupied during all three.
MINUTES = {1: (225, 20, 40), 2: (30, 15, 15), 3: (55, 10, 10), 4: (50, 15, 15), 5: (255, 20, 40), 6: (10, 10, 10)}
MACHINES = {1: ("A", "B"), 2: ("C", "D"), 3: ("E",), 4: ("C", "D"), 5: ("A", "B"), 6: ("E",)}
GROUPS = {"A": "diffusion", "B": "diffusion", "C": "implantation", "D": "implantation", "E": "lithography"}
STARTS = {"Pa": 51, "Pb": 30}  # lots per week; the three test lots per week are left out
STEP_CHANGE, PRODUCT_CHANGE, BOTH = 10, 5, 12  # setups of machine E
SHIFT, DAY = 720, 1440

# Planned maintenance: first start, repeated after, minutes. In the original it may move within a shift or a day. Here it is fixed,
# and two machines of one group are never maintained at the same time.
MAINTENANCE = {"A": (300, DAY, 75), "B": (1020, DAY, 75), "C": (60, SHIFT, 120), "D": (420, SHIFT, 120), "E": (240, SHIFT, 30)}

# Breakdowns of the implanters: 50 +/- 26 hours after the last repair, for 420 +/- 60 minutes
FAILURE_HOURS, REPAIR_MINUTES = (24, 76), (360, 480)


def factory() -> Factory:
    def step(number: int, product: str) -> Step:
        family = {1: "step 1", 5: f"step 5 of {product}"}.get(number, "")  # step 1 may mix the products, step 5 may not
        setup = f"{number}/{product}" if number in (3, 6) else ""
        return Step(GROUPS[MACHINES[number][0]], sum(MINUTES[number]), MACHINES[number], family, setup)

    states = [(n, p) for n in (3, 6) for p in STARTS]
    setups = {(f"{a}/{p}", f"{b}/{q}"): BOTH if a != b and p != q else STEP_CHANGE if a != b else PRODUCT_CHANGE for a, p in states for b, q in states if (a, p) != (b, q)}
    machines = tuple(Machine(name, group, 3 if group == "diffusion" else 1) for name, group in GROUPS.items())
    return Factory("mini-fab", machines, {p: tuple(step(n, p) for n in MINUTES) for p in STARTS}, setups, {name: sum(REPAIR_MINUTES) // 2 for name in GROUPS})
