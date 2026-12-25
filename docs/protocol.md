# Rules for the final experiments

**DRAFT: the numbers marked PILOT are filled in after the pilot, and this page is pushed before the first final run.** What turned out differently is listed in [results](results/README.md) and not changed here.

## The question

Can constraint-based scheduling and dynamic rescheduling improve completion times, delivery and the use of equipment compared with dispatching rules, and when can they not?

## Problems

Two factories, six scenarios for each ([model](model.md)), and three sizes: 20, 50 and 100 lots, urgent ones not counted (PILOT). Seeds from 1 on; how many is written below. The pilot used seeds from 1000 on. All methods get the same problem for a seed: the same lots, due dates, releases, breakdowns and repair times. The problems are made before and without any method.

- **20 and 50 lots are short problems** that begin with a partly filled factory. They have no steady state. Throughput, utilization and work in progress are interpreted only for 100 lots.
- **Mini-Fab, breakdowns and combined, 20 lots: left out.** The first breakdown comes after 24 hours at the earliest, when these problems are nearly over.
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

look-ahead and dynamic make a new plan after each breakdown, repair and urgent lot, and otherwise every 480 minutes (PILOT). Without surprises, plan-order, dynamic and full-knowledge are the same, so there only dynamic is calculated.

**Settings of the rules** (how long a lot waits for a setup or a fuller batch, whether weights come first, and the two parameters of ATC) are the best ones of the pilot for each rule, factory and scenario: ten seeds, 50 and 100 lots, 40 candidates for each rule and 160 for ATC. The measure is the mean weighted tardiness of each size, divided by the best mean of that size, averaged over both sizes. plan-priority uses the frame of the rules with the patience of ATC. No setting was chosen with a final seed.

**Solver:** OR-Tools 9.15.6755, one worker, seed 1, a window of 1,440 minutes with at most 160 operations, and 2 units of deterministic work for each plan (PILOT). This limit does not depend on the speed or the load of the computer. The time for planning is not added to the simulated time: a plan takes some seconds, and the smallest unit of the simulation is a minute.

## Main comparison

For 50 lots, separately for each of the 12 combinations of factory and scenario. Measure: weighted tardiness, as a difference for each seed. Two questions in a fixed order:

1. **dynamic against the rule that was best in the pilot:** does the whole method help?
2. **dynamic against look-ahead:** does the solver help, or is looking ahead enough? This is asked only where the first answer is "better". "The solver improves" is written only from this comparison.

- **"Better"** is written only if the whole interval of the mean difference is below 0, and the mean is reduced by more than 5%. "Worse" in the same way. "Equal within 5%" means that the whole interval lies within 5% of the mean of the other method. Everything else is **"not decided"**, which does not mean equal.
- The interval is Student's t for paired differences with a confidence of 1 - 0.05/12. So all statements together hold with about 95%. The differences are skewed, so this is an approximation. The differences of all seeds are published.
- **In normal, busy and bottleneck nothing unexpected happens.** There, dynamic simulates all rules exactly and takes the best one. It cannot be worse than a rule, and only the size of the gain is a result. In the other three scenarios it can lose.

All other comparisons are descriptive, with 95% intervals without correction, and are called so. The most important ones: dynamic against the two fixed plans and against full knowledge, and the other sizes.

**Number of seeds:** PILOT, from the spread of the differences on pilot seeds.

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

For 50 lots, seeds 1 to 10, both factories, all rules, look-ahead and dynamic, one change at a time:

- **Hidden processing times:** the real times differ from the planned ones by up to 10% and up to 25%, evenly spread. Scenarios normal and combined, because planning gains most where nothing unexpected happens.
- Scenario combined: breakdowns destroy the work; due dates of ordinary lots 20% earlier and later (with 20% earlier ones, about a tenth of the synthetic lots cannot be on time); arrivals of 70% and 90%; twice as many breakdowns; a quarter and four times the work of the solver; planning every 240 and every 960 minutes.

The rules keep the settings of the pilot in all of these.

## Solver times

Measured separately, one at a time, on mains power and with no other programs: the same planning problems of the pilot seeds with 25 to 400 operations, with one and with eight workers.
