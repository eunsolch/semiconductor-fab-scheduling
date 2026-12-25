# Rules for the final experiments

This page was written after the pilot and before the first final run, and pushed to GitHub before it. It is not changed afterwards. What turned out differently is listed in [results](results/README.md).

## The question

Can constraint-based scheduling and dynamic rescheduling improve completion times, delivery and the use of equipment compared with dispatching rules, and when can they not?

## Problems

Two factories, six scenarios for each ([model](model.md)), and three sizes: 20, 50 and 100 lots, urgent ones not counted. Seeds from 1 on; how many is written [below](#number-of-runs). The pilot used seeds from 1000 on. All methods get the same problem for a seed: the same lots, due dates, releases, breakdowns and repair times. The problems are made before and without any method.

- **20 and 50 lots are short problems** that begin with a partly filled factory. They have no steady state. Throughput, utilization and work in progress are interpreted only for 100 lots.
- **Mini-Fab, breakdowns and combined, 20 lots: left out.** The first breakdown comes after 24 hours at the earliest, when these problems are nearly over.
- **100 lots: only normal and combined,** because these problems take the most computing time.
- For every combination, the number of breakdowns and the reached load are published.

## Methods

| Name | What it does |
|---|---|
| FIFO, SPT, EDD, CR, ATC | Dispatching rules. All put urgent lots first and share the same treatment of setups and batches |
| look-ahead | Before each plan, all five rules (and the plan so far) are simulated into the future with what is known, and the best one becomes the plan. No solver. **It shows what is gained by looking ahead alone** |
| plan-order | One CP-SAT plan at the start. Machines keep their order, delays move everything to the right |
| plan-priority | The same plan, but only as priorities for waiting lots |
| dynamic | Like look-ahead, and then CP-SAT improves the next hours of the best plan |
| full-knowledge | Like dynamic, but breakdowns and urgent lots are known from the start. **A reference, not a usable method, and not a proven bound** |

look-ahead and dynamic make a new plan after each breakdown, repair and urgent lot, and otherwise every 480 minutes. Without surprises, plan-order, dynamic and full-knowledge are the same, so there only dynamic is calculated.

**Settings of the rules** (how long a lot waits for a setup or a fuller batch, whether weights come first, and the two parameters of ATC) are the best ones of the pilot for each rule, factory and scenario: ten seeds, 50 and 100 lots, 40 candidates for each rule and 160 for ATC. The measure is the mean weighted tardiness of each size, divided by the best mean of that size, averaged over both sizes. plan-priority uses the frame of the rules with the patience of ATC. No setting was chosen with a final seed.

**Solver:** OR-Tools 9.15.6755, one worker, seed 1, a window of 2,880 minutes with at most 240 operations, and 2 units of deterministic work for each plan. This limit does not depend on the speed or the load of the computer. The time for planning is not added to the simulated time: a plan takes some seconds, and the smallest unit of the simulation is a minute.

## Main comparison

For 50 lots, separately for each of the 12 combinations of factory and scenario. Measure: weighted tardiness, as a difference for each seed. Two questions in a fixed order:

1. **dynamic against the rule that was best in the pilot:** does the whole method help?
2. **dynamic against look-ahead:** does the solver help, or is looking ahead enough? This is asked only where the first answer is "better". "The solver improves" is written only from this comparison.

- **"Better"** is written only if the whole interval of the mean difference is below 0, and the mean is reduced by more than 5%. "Worse" in the same way. "Equal within 5%" means that the whole interval lies within 5% of the mean of the other method. Everything else is **"not decided"**, which does not mean equal.
- The interval is Student's t for paired differences with a confidence of 1 - 0.05/12. So all statements together hold with about 95%. The differences are skewed, so this is an approximation. The differences of all seeds are published.
- **In normal, busy and bottleneck nothing unexpected happens.** There, dynamic simulates all rules exactly and takes the best one. It cannot be worse than a rule, and only the size of the gain is a result. In the other three scenarios it can lose.

All other comparisons are descriptive, with 95% intervals without correction, and are called so. The most important ones: dynamic against the two fixed plans and against full knowledge, and the other sizes.

## Number of runs

| Part | Seeds |
|---|---|
| **50 lots, all 12 combinations (main comparison)** | **1 to 20** |
| Full knowledge, 50 lots, breakdowns, urgent and combined | 1 to 10 |
| 20 lots, ten combinations | 1 to 20 |
| 100 lots, normal and combined | 1 to 10 |
| Sensitivity: hidden processing times | 1 to 10 |
| Other sensitivity | 1 to 5 |

The first draft had more runs: full knowledge for every size and seed, 100 lots for all scenarios, and ten seeds for every sensitivity analysis. The pilot showed that this would take about 22 hours on the computer used, so it was reduced to an estimated 13 hours before the first final run. With the times of the second pilot it is about 9 to 10 hours. The main comparison was not reduced. Everything with fewer than 20 seeds is descriptive, and methods are only compared on seeds that both have.

What 20 seeds can show follows from the second pilot (seeds 1000 to 1007, the settings of this page). A difference has to be about as large as "plus or minus" to be told from 0. This interval is itself uncertain, because it comes from eight seeds.

<!-- spread -->
| Factory | Scenario | Best rule | Its weighted tardiness | dynamic against the rule | Interval with 20 seeds, plus or minus | dynamic against look-ahead | Interval with 20 seeds, plus or minus |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | ATC | 3,306 | -60% | 26% | -46% | 30% |
| Mini-Fab | busy | ATC | 8,561 | -51% | 16% | -28% | 14% |
| Mini-Fab | bottleneck | ATC | 12,505 | -47% | 19% | -42% | 20% |
| Mini-Fab | breakdowns | ATC | 5,297 | -67% | 8% | -39% | 23% |
| Mini-Fab | urgent | ATC | 16,067 | -20% | 23% | +1% | 20% |
| Mini-Fab | combined | ATC | 20,789 | -23% | 11% | -9% | 8% |
| Synthetic | normal | ATC | 2,441 | -33% | 10% | -18% | 8% |
| Synthetic | busy | ATC | 5,271 | -33% | 26% | -2% | 5% |
| Synthetic | bottleneck | CR | 10,975 | -29% | 9% | -7% | 7% |
| Synthetic | breakdowns | ATC | 5,862 | -16% | 15% | -15% | 13% |
| Synthetic | urgent | ATC | 8,779 | -27% | 14% | -8% | 5% |
| Synthetic | combined | ATC | 16,273 | -21% | 13% | -14% | 11% |
<!-- end -->

The two columns with changes are hints and not results. The rules were tuned on the same seeds, and for busy and combined the window was chosen on half of them.

## Choice of the planning settings

One setting was changed at a time, on the seeds 1000 to 1003 with 50 lots. The table has the mean weighted tardiness.

<!-- planning -->
| Setting | Mini-Fab, busy | Mini-Fab, combined | Synthetic, busy | Synthetic, combined | Mean ratio to the start | Seconds for a run |
| --- | --- | --- | --- | --- | --- | --- |
| **start:** window 1,440, work 2, every 480 minutes | 4,290 | 17,070 | 4,196 | 15,720 | 100% | 67 |
| window 960 | 4,107 | 16,061 | 4,203 | 15,677 | 97% | 60 |
| window 2,880, at most 240 operations | 3,315 | 16,457 | 3,618 | 13,457 | 86% | 99 |
| work 1 | 4,310 | 15,782 | 4,268 | 15,014 | 98% | 37 |
| work 4 | 4,108 | 16,338 | 3,530 | 14,342 | 92% | 130 |
| every 240 minutes | 3,991 | 16,284 | 3,792 | 15,720 | 95% | 94 |
| every 960 minutes | 4,076 | 18,358 | 4,541 | 15,820 | 103% | 54 |
<!-- end -->

The larger window was chosen for both factories. With four seeds, much of the difference between the rows can be chance, and the best of seven rows looks better than it is. Combinations of several changes were not tested.

## Measures

- **For all lots, simulated until the last one is finished:** weighted, mean and maximum tardiness, share of lots on time, waiting time at the busiest group, makespan. Also separately for ordinary and urgent lots. So no late lot can be left out.
- **For all lots with their whole route** (not those that were inside at minute 0): mean and 95th percentile of the cycle time, and the flow factor (cycle time / raw processing time).
- **From minute 0 to the last planned release, the same window for all methods:** throughput, mean work in progress, utilization of each group (work and setup), queue length at the busiest group, and the number of unfinished lots at the end.
- **Disruptions:** weighted tardiness compared with the same lots without the disruption, and the time until the queue of the broken group is as short as before.
- **Stability:** share of operations that a new plan moves to another machine, and mean change of their planned start.
- **Computing:** time for each plan, gap between solution and proven bound, number of operations.

## Failures

A run may take one hour and 3 GB of memory. Runs that fail, take too long or break a rule of the validator are reported with their number and are never replaced or left out silently. If a method has such runs, its means are not compared. An answer of the solver that is impossible ("infeasible" although a rule has a schedule, or a "proven" bound above a schedule that exists) is counted as a mistake of the solver.

## Sensitivity

For 50 lots, both factories, all rules, look-ahead and dynamic, one change at a time:

- **Hidden processing times:** the real times differ from the planned ones by up to 10% and up to 25%, evenly spread. Scenarios normal and combined, because planning gains most where nothing unexpected happens.
- Scenario combined: breakdowns destroy the work; due dates of ordinary lots 20% earlier and later (with 20% earlier ones, about a tenth of the synthetic lots cannot be on time); arrivals of 70% and 90%; twice as many breakdowns; a quarter and four times the work of the solver; planning every 240 and every 960 minutes.

The rules keep the settings of the pilot in all of these.

## Solver times

Measured separately, one at a time, on mains power and with no other programs: the same planning problems of the pilot seeds with 10 to 400 operations. One worker with 0.5, 2 and 8 units of work; one worker with 2 units but without the search in neighbourhoods that belongs to this project (CP-SAT alone); and eight workers for the time of 2 units.
