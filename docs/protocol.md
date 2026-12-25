# Rules for the final experiments

**DRAFT: the numbers marked PILOT are filled in after the pilot, and this page is pushed before the first final run.** What turned out differently is listed in [results](results/README.md) and not changed here.

## The question

Can constraint-based scheduling and dynamic rescheduling improve completion times, delivery and the use of equipment compared with dispatching rules, and when can they not?

## Problems

Two factories, six scenarios for each ([model](model.md)), and three sizes: 15, 40 and 100 lots (PILOT). Seeds 1 to 20 for 15 and 40 lots, 1 to 10 for 100 lots. The pilot used seeds from 1000 on. All methods get the same problem for a seed: the same lots, due dates, releases, breakdowns and repair times. The problems are made before and without any method.

## Methods

| Name | What it does |
|---|---|
| FIFO, SPT, EDD, CR, ATC | Dispatching rules. All put urgent lots first and share the same treatment of setups and batches |
| look-ahead | Before each plan, all five rules (and the plan so far) are simulated into the future with what is known, and the best one becomes the plan. No solver. **It shows what is gained by looking ahead alone** |
| plan-order | One CP-SAT plan at the start. Machines keep their order, delays move everything to the right |
| plan-priority | The same plan, but only as priorities for waiting lots |
| dynamic | Like look-ahead, and then CP-SAT improves the next hours of the best plan |
| full-knowledge | Like dynamic, but breakdowns and urgent lots are known from the start. **A reference, not a usable method, and not a proven bound** |

look-ahead and dynamic make a new plan after each breakdown, repair and urgent lot, and otherwise every 480 minutes (PILOT). Without surprises, plan-order, dynamic and full-knowledge are the same, so there only dynamic is calculated.

**Settings of the rules** (how long a lot waits for a setup or a fuller batch, whether weights come first, and the two parameters of ATC) are the best ones of the pilot for each rule, factory and scenario. No setting was chosen with a final seed.

**Solver:** OR-Tools 9.15.6755, one worker, seed 1, a window of 1,440 minutes with at most 160 operations, and 2 units of deterministic work for each plan (PILOT). This limit does not depend on the speed or the load of the computer. The time for planning is not added to the simulated time: a plan takes some seconds, and the smallest unit of the simulation is a minute.

## Main comparison

**dynamic against the rule that was best in the pilot,** for 40 lots, separately for each of the 12 combinations of factory and scenario. Measure: weighted tardiness, as a difference for each seed.

- **"Better"** is written only if the whole interval of the mean difference is below 0, and the mean is reduced by more than 5%. "Worse" in the same way. Everything else is "no clear difference".
- The interval is Student's t for paired differences. Its confidence is 1 - 0.05/12, so that all 12 statements together hold with 95% (Bonferroni).

All other comparisons are descriptive, with 95% intervals without correction, and are called so. The most important ones: dynamic against look-ahead (what does the solver add?), dynamic against the two fixed plans, and the other sizes.

## Measures

- **For all lots, simulated until the last one is finished:** weighted, mean and maximum tardiness, share of lots on time, mean and 95th percentile of the cycle time, makespan. Also separately for ordinary and urgent lots. So no late lot can be left out.
- **From minute 0 to the last planned release, the same window for all methods:** throughput, mean work in progress, utilization of each group (work and setup), queue and waiting time at the busiest group, and the number of unfinished lots at the end.
- **Disruptions:** weighted tardiness compared with the same lots without the disruption, and the time until the queue of the broken group is as short as before.
- **Stability:** share of operations that a new plan moves to another machine, and mean change of their planned start.
- **Computing:** time for each plan, gap between solution and proven bound, number of operations.

## Failures

A run may take one hour and 3 GB of memory. Runs that fail, take too long or break a rule of the validator are reported with their number and are never replaced or left out silently. If a method has such runs, its means are not compared. An answer of the solver that is impossible ("infeasible" although a rule has a schedule, "optimal" although a rule is better) is counted as a mistake of the solver.

## Sensitivity

For 40 lots, scenario "combined", seeds 1 to 10, both factories, one change at a time: breakdowns destroy the work; due dates 20% earlier and later; load of 70% and 90%; twice as many breakdowns; a quarter and four times the work of the solver; planning every 240 and every 960 minutes.

## Solver times

Measured separately, one at a time, on mains power and with no other programs: the same planning problems of the pilot seeds with 25 to 400 operations, with one and with eight workers.
