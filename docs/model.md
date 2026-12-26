# The model of the fab, and what it leaves out

Lots move through machines. One lot is the smallest unit; single wafers are not modelled. Time is counted in whole minutes. Everything here is an abstraction for the study of scheduling. **None of it is a specification of a real process, and no data of a real factory was used.**

## Rules that hold for every method

The simulator enforces them, and the [validator](../src/fab_scheduling/validator.py) checks them again without using code of the simulator.

| Rule | Meaning |
|---|---|
| **Route** | Every product has a fixed sequence of steps. Lots visit the same machine group several times (reentrant flow) |
| **Eligibility** | Each step names the machines that can do it. Critical steps can use fewer machines |
| **Machines** | One run at a time. A run cannot be interrupted on purpose |
| **Batches** | Furnaces take up to three lots. They must belong to the same family, start together and end together |
| **Setups** | In lithography, changing the step or the product takes time. The setup lies directly before the run that needs it. The first run of a machine needs none |
| **Release** | No step starts before the release of its lot. A part of the lots is already in the factory at minute 0, somewhere on its route |
| **Maintenance** | Planned and known from the beginning. A run starts only if it would end before the next maintenance |
| **Breakdowns** | A machine stops at once, whether it is working or not. **The lots stay in the machine, and the work goes on after the repair.** If maintenance comes in this extended time, the work stands still again |
| **Variant "restart"** | Only for a sensitivity analysis: the breakdown destroys the work, and the lots wait again for the same step, on any eligible machine. A setup that had begun counts as made |
| **Events at the same minute** | Finished runs, machines that come back, machines that stop, new lots. Then the method decides, once |

**Processing times are known exactly.** That favours every method that plans ahead. A sensitivity analysis lets the real times differ from the planned ones without anybody knowing.

Not modelled: scrapped lots (in the original Mini-Fab, a breakdown destroys the lot), rework, sampling, yield, and time limits between two steps.

**Due date** = release + raw processing time of the steps that are left x a factor that is drawn for every lot: 1.4 to 3.0 in the Mini-Fab, where lots wait for full batches, 1.2 to 2.0 in the synthetic fab, and 1.2 to 1.5 for urgent lots. Weights of 1, 2 and 4 stand for 60%, 30% and 10% of the lots. Urgent lots have a weight of 10.

**Lots at the start:** half of all lots, but at most 12 (Mini-Fab) or 18 (synthetic), are in the factory at minute 0, before a step drawn at random. The others are released at nearly even intervals.

## The dispatching rules

A free machine takes the waiting lot with the smallest value, with ATC the largest. *t*: now, *d*: due date, *w*: weight, *p*: minutes of this step, *R*: minutes of this and all later steps.

| Rule | Value |
|---|---|
| **FIFO** | Arrival at the queue of this step |
| **SPT** | *p* |
| **EDD** | *d* |
| **CR** | (1 + *d* - *t*) / (1 + *R*) before the due date. For late lots 1 / ((1 + *t* - *d*)(1 + *R*)) - 1, so that they come first, and more lateness and more work make a lot more urgent (Rose 2002) |
| **ATC** | (*w* / *p*) x exp(-max(0, *d* - *t* - *p* - *f* x *L*) / (*k* x *m*)), with *L* the minutes of the later steps and *m* the mean step time of the route. The flow factor *f* and the look-ahead *k* are tuned |

All rules share the same frame:

1. Urgent lots go first, or every class of weight ("heavy lots first").
2. In lithography, lots that need no setup go first, until another lot has waited longer than the patience for setups.
3. A furnace takes lots of one family, in the order of the rule, until it is full. A batch that is not full waits until the oldest waiting lot of its family has waited for the patience for batches. It does not wait with an urgent lot, not if no other lot can come, and not beyond the last start before maintenance.
4. If several batches could start, the class of step 1 decides first. **Then a full batch goes before one that is not full,** and only then the rule decides, with the best lot of each batch.
5. Everywhere else the rule decides directly. Ties are broken by arrival at the machine, then release, then name. If several machines are free, those that can do fewer kinds of steps choose first.

A patience of 0 means that setups play no role, or that a batch starts at once. Both patiences, "heavy lots first", *f* and *k* are [tuned](results/README.md#settings-of-the-rules).

## What a method knows

Known: the state of all machines and lots, all routes and times, the maintenance calendar, and the planned releases with their due dates. **Unknown until it happens:** every breakdown, and every urgent lot. During a repair only the mean repair time is known. If the repair takes longer, another quarter of the mean is expected. The [observation](../src/fab_scheduling/simulator.py) that a method gets contains nothing else, and [tests](../tests/test_simulator.py) change the future and check that no earlier decision changes.

## The Mini-Fab adaptation

Source: slides of Arizona State University that cite Intel's specification of 1994 ([sources](sources.md)).

| | Source | Here |
|---|---|---|
| Machines and steps | A, B: steps 1 and 5. C, D: 2 and 4. E: 3 and 6 | The same |
| Minutes, with loading and unloading | 285, 60, 75, 80, 315, 30 | The same. The machine is occupied during loading and unloading |
| Batches on A, B | 3 lots. Step 1 may mix products, step 5 may not | **Up to 3** lots, same mixing rules |
| Setups on E | 10 (step), 5 (product), 12 (both) | The same |
| Products | 51 and 30 lots per week, and 3 test lots | Two products in the same ratio. **No test lots** |
| Maintenance | A, B: 75 minutes per day. C, D: 120 per shift. E: 30 per shift. It may move within a window | The same amounts **at fixed times** |
| Breakdowns of C, D | Every 50 ± 26 hours, for 420 ± 60 minutes, only while running | The same distributions, uniform, but **at any time**, so that all methods meet the same events. Only in the scenarios with breakdowns |
| Two operators and a technician with breaks | Needed for loading, setups and maintenance | **Left out** |
| Transport, limited buffers | 4 minutes, one lot at a time; 12 or 18 lots | **Left out** |
| Due dates, weights | None | Added |

**Why batches and setups had to stay.** With 84 lots per week, the furnaces need 88% of their time for full batches of three, but 105% for batches of 2.5. Lithography needs 91% without setups and 100% if every second run needs one of ten minutes. A model without batches and setups would leave out what makes this factory difficult.

**This is not a reproduction of the original benchmark,** and results cannot be compared with published ones.

## The synthetic fab

Invented for this project: 14 machines in six groups (cleaning, deposition, thermal processing, lithography, etching, inspection), three products with two or three layers, 10 or 15 steps. Each layer passes cleaning, film, lithography, etching and inspection. Oxide and nitride films are made in furnaces, metal films in deposition. Critical layers can use only two of the three lithography machines and two of the three etchers. Changing the reticle takes 8 minutes for another layer and 14 for another product. Each machine has 60 minutes of maintenance per day. In the scenarios with breakdowns, each machine fails after 48 hours on average (exponential), for 30 to 210 minutes.

## Scenarios

| Scenario | Planned arrivals, as a share of the capacity | Special |
|---|---|---|
| Normal | 80% | |
| Busy | 92% | |
| Bottleneck | 92% | Mini-Fab: only one implanter. Synthetic: lithography takes 40% longer |
| Breakdowns | 80% | The lots of "normal", with breakdowns |
| Urgent | 80% | The lots of "normal", and 8% more that are urgent |
| Combined | 80% | The lots of "normal", with both |

The share is that of the busiest group, calculated with full batches, without setups, and without the time for maintenance. **The real load differs:** setups, breakdowns and urgent lots come on top, and with few lots the factory is not in a steady state. The [results](results/README.md#load) show what was reached.

All random numbers come from the seed, with separate streams for lots, urgent lots, the breakdowns of each machine, and the hidden times.
