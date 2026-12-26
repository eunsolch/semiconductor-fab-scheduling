# All results

Every table is generated from the files in this folder with `python -m benchmarks.report`. The [protocol of the experiments](../protocol.md) was fixed before the final runs. Weighted tardiness is in minutes, summed over all lots of a problem, and lower is better. **All results come from simulated factories.** What they mean is discussed in the [analysis](../analysis.md).

| File | Content |
|---|---|
| [runs.csv](runs.csv) | One row for each run, with all measures, also for runs that failed |
| [schedules.jsonl.gz](schedules.jsonl.gz) | Every schedule made with the solver. The others follow exactly from the seed, so their checksum is in the table |
| [plans.csv.gz](plans.csv.gz) | One row for each plan: reason, size, solver status, gap, time |
| [environment.json](environment.json) | Computer, versions, commit, and the state of memory and temperature |
| [follow-up](follow-up) | The same files for a [question that came from the results](#more-frequent-plans) |
| [timing.json](timing.json), [example.json](example.json) | The separate measurement of solver times, and the plans of one figure |
| [figures.json](figures.json) | Checksums of the figures, and of the files they were drawn from |
| [pilot_rules.json](pilot_rules.json), [pilot_planning.csv](pilot_planning.csv), [pilot_spread.csv](pilot_spread.csv) | The pilot |

"Rule" always means the rule that was best **in the pilot**. "The solver" means CP-SAT together with a neighbourhood search that belongs to this project: 20% of the work goes to the complete planning problem, and the rest to small parts of it, which CP-SAT solves one after the other. [Solver times](#solver-times) shows what CP-SAT reaches alone. The plans are possible schedules, and most of them are not proven to be the best ones. In brackets: 95% interval of the mean paired difference, or the corrected interval in the main comparison.

## Main comparison

50 lots, 20 seeds. The second question is asked only where the first answer is "better". **In normal, busy and bottleneck the direction is no surprise:** dynamic starts from the same plan as look-ahead there, and takes a plan of the solver only if an exact simulation shows that it is better. Only the size of the gain is a result. The scenarios with surprises are the real test.

<!-- main -->
| Factory | Scenario | Best rule of the pilot | Its weighted tardiness | look-ahead | dynamic | dynamic against the rule | Verdict | dynamic against look-ahead | Does the solver help? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | ATC | 5,087 | 3,544 | 2,216 | -56% (-83% to -30%) | **better** | -37% (-56% to -19%) | **better** |
| Mini-Fab | busy | ATC | 10,554 | 7,550 | 6,017 | -43% (-59% to -27%) | **better** | -20% (-33% to -7%) | **better** |
| Mini-Fab | bottleneck | ATC | 16,322 | 14,660 | 9,956 | -39% (-56% to -22%) | **better** | -32% (-42% to -22%) | **better** |
| Mini-Fab | breakdowns | ATC | 6,742 | 4,944 | 4,041 | -40% (-60% to -20%) | **better** | -18% (-38% to +1%) | **not decided** |
| Mini-Fab | urgent | ATC | 18,070 | 15,164 | 12,686 | -30% (-43% to -16%) | **better** | -16% (-30% to -2%) | **better** |
| Mini-Fab | combined | ATC | 23,007 | 19,905 | 15,796 | -31% (-50% to -12%) | **better** | -21% (-31% to -11%) | **better** |
| Synthetic | normal | ATC | 2,052 | 1,513 | 1,198 | -42% (-65% to -18%) | **better** | -21% (-32% to -10%) | **better** |
| Synthetic | busy | ATC | 4,258 | 3,044 | 2,809 | -34% (-57% to -11%) | **better** | -8% (-12% to -4%) | **better** |
| Synthetic | bottleneck | CR | 8,740 | 5,886 | 5,357 | -39% (-55% to -22%) | **better** | -9% (-12% to -6%) | **better** |
| Synthetic | breakdowns | ATC | 5,444 | 4,810 | 4,015 | -26% (-46% to -7%) | **better** | -17% (-30% to -3%) | **better** |
| Synthetic | urgent | ATC | 7,082 | 5,262 | 4,547 | -36% (-61% to -11%) | **better** | -14% (-23% to -4%) | **better** |
| Synthetic | combined | ATC | 13,888 | 10,775 | 10,365 | -25% (-40% to -10%) | **better** | -4% (-16% to +8%) | **not decided** |
<!-- end -->

![Change of the weighted tardiness for every scenario](comparison.png)

- **Against the best rule, dynamic is better in all 12 combinations,** with 25% to 56% less weighted tardiness. In the six calm ones the direction follows from the method. In the six with surprises it could have lost, and did not.
- **The solver has a clear part in 10 of 12,** with 8% to 37% less than look-ahead. With surprises, it is 4 of 6.
- **Two are not decided:** Mini-Fab with breakdowns, and the synthetic fab with everything combined (-4%). There, looking ahead without a solver may be enough.
- **A large part of the gain needs no solver.** look-ahead alone reaches 26% to 88% of it.

### Problem by problem

**Added after the results were known,** to see if the verdicts depend on the method of the statistics. The table counts the problems in which dynamic had less weighted tardiness, and shows the median change for one problem with the range of the middle half. "p" is the share of all combinations of signs that give a mean difference at least as far from 0 as the real one, in either direction; it needs no normal distribution. Below 0.0042 (0.05 / 12) it agrees with "better", and it does so in the same 22 of 24 cases. The last columns compare with the rule that was best on these seeds, which nobody can know before.

<!-- pairs -->
| Factory | Scenario | dynamic better than the rule | p | Change for one problem: median (middle half) | dynamic better than look-ahead | p | Change for one problem: median (middle half) | Best rule on these seeds | dynamic against it |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 20 of 20 | <0.0001 | -56% (-67% to -46%) | 20 of 20 | <0.0001 | -34% (-47% to -28%) | ATC | -56% (-73% to -40%) |
| Mini-Fab | busy | 20 of 20 | <0.0001 | -44% (-59% to -29%) | 17 of 20 | <0.0001 | -21% (-28% to -11%) | ATC | -43% (-53% to -33%) |
| Mini-Fab | bottleneck | 20 of 20 | <0.0001 | -41% (-54% to -33%) | 20 of 20 | <0.0001 | -35% (-48% to -26%) | ATC | -39% (-50% to -28%) |
| Mini-Fab | breakdowns | 20 of 20 | <0.0001 | -35% (-50% to -27%) | 14 of 20 | 0.0067 | -21% (-30% to +3%) | ATC | -40% (-53% to -27%) |
| Mini-Fab | urgent | 17 of 20 | <0.0001 | -36% (-47% to -19%) | 17 of 20 | 0.0008 | -16% (-29% to -7%) | ATC | -30% (-39% to -21%) |
| Mini-Fab | combined | 19 of 20 | <0.0001 | -30% (-43% to -19%) | 19 of 20 | <0.0001 | -21% (-31% to -12%) | ATC | -31% (-43% to -19%) |
| Synthetic | normal | 20 of 20 | <0.0001 | -36% (-64% to -24%) | 19 of 20 | <0.0001 | -19% (-39% to -12%) | ATC | -42% (-57% to -26%) |
| Synthetic | busy | 20 of 20 | <0.0001 | -32% (-56% to -14%) | 18 of 20 | <0.0001 | -8% (-11% to -3%) | ATC | -34% (-49% to -19%) |
| Synthetic | bottleneck | 20 of 20 | <0.0001 | -40% (-48% to -30%) | 19 of 20 | <0.0001 | -9% (-14% to -6%) | CR | -39% (-49% to -28%) |
| Synthetic | breakdowns | 16 of 20 | 0.0006 | -29% (-40% to -5%) | 15 of 20 | 0.0009 | -20% (-29% to -2%) | ATC | -26% (-39% to -14%) |
| Synthetic | urgent | 20 of 20 | <0.0001 | -30% (-57% to -15%) | 18 of 20 | <0.0001 | -14% (-26% to -4%) | ATC | -36% (-52% to -20%) |
| Synthetic | combined | 16 of 20 | <0.0001 | -31% (-38% to -15%) | 13 of 20 | 0.3022 | -3% (-13% to +3%) | CR | -19% (-28% to -10%) |
<!-- end -->

## All methods

Mean weighted tardiness, 50 lots, 20 seeds. The lowest one of each row is bold. Where nothing unexpected happens, the fixed plan is the dynamic one.

<!-- methods -->
| Factory | Scenario | FIFO | SPT | EDD | CR | ATC | look-ahead | plan-order | plan-priority | dynamic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 10,191 | 9,379 | 6,467 | 5,931 | 5,087 | 3,544 | **2,216** |  | **2,216** |
| Mini-Fab | busy | 17,719 | 16,496 | 11,385 | 12,417 | 10,554 | 7,550 | **6,017** |  | **6,017** |
| Mini-Fab | bottleneck | 29,872 | 39,043 | 19,518 | 20,236 | 16,322 | 14,660 | **9,956** |  | **9,956** |
| Mini-Fab | breakdowns | 12,080 | 11,453 | 8,861 | 8,400 | 6,742 | 4,944 | 35,066 | 8,937 | **4,041** |
| Mini-Fab | urgent | 22,340 | 22,336 | 18,618 | 19,017 | 18,070 | 15,164 | 91,452 | 21,103 | **12,686** |
| Mini-Fab | combined | 25,143 | 26,113 | 23,320 | 24,838 | 23,007 | 19,905 | 110,481 | 26,241 | **15,796** |
| Synthetic | normal | 4,428 | 5,379 | 3,767 | 2,536 | 2,052 | 1,513 | **1,198** |  | **1,198** |
| Synthetic | busy | 7,830 | 9,106 | 6,690 | 4,866 | 4,258 | 3,044 | **2,809** |  | **2,809** |
| Synthetic | bottleneck | 13,834 | 15,590 | 9,311 | 8,740 | 9,551 | 5,886 | **5,357** |  | **5,357** |
| Synthetic | breakdowns | 7,623 | 9,927 | 8,232 | 6,036 | 5,444 | 4,810 | 40,520 | 6,263 | **4,015** |
| Synthetic | urgent | 10,790 | 12,218 | 9,243 | 7,293 | 7,082 | 5,262 | 37,816 | 8,459 | **4,547** |
| Synthetic | combined | 15,027 | 17,896 | 14,078 | 12,817 | 13,888 | 10,775 | 56,311 | 14,265 | **10,365** |
<!-- end -->

![All methods in relation to the best rule](methods.png)

One problem as an example (Mini-Fab, combined, seed 2, the first four days): weighted tardiness 25,506 with ATC and 17,833 with dynamic. Light: first visit to a machine group. Dark: second visit.

![The same problem with ATC and with dynamic rescheduling](gantt.png)

- **A plan that is never changed does not survive the first surprise.** plan-order has 4 to 7 times the weighted tardiness of the best rule. Used only as priorities, the same plan is 3% to 33% worse than the rule. Without new plans, the gain is lost. With urgent lots, plan-order has an additional disadvantage ([details](#what-differs-from-the-protocol)), so plan-priority is the fairer comparison.
- **The choice of the rule matters, too.** The worst of the five tuned rules has up to 2.6 times the weighted tardiness of the best one.
- **The pilot chose the best rule in 11 of 12 combinations.** In the synthetic fab, combined, CR was better than ATC on the final seeds. Against CR, the gain of dynamic is 19% and not 25%.

## Full knowledge

How much would it be worth to know every breakdown and urgent lot from the start? 50 lots, only seeds 1 to 10. A reference and not a proven bound: the solver has the same limits for each plan.

<!-- reference -->
| Factory | Scenario | Best rule of the pilot | look-ahead | dynamic | full-knowledge | full-knowledge against dynamic |
| --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | breakdowns | 6,856 | 4,611 | 3,793 | 2,312 | -39% (-59% to -19%) |
| Mini-Fab | urgent | 18,217 | 15,239 | 12,105 | 11,244 | -7% (-23% to +9%) |
| Mini-Fab | combined | 24,805 | 20,127 | 15,243 | 14,871 | -2% (-16% to +11%) |
| Synthetic | breakdowns | 5,711 | 5,109 | 4,182 | 4,392 | +5% (-12% to +22%) |
| Synthetic | urgent | 7,206 | 5,506 | 4,992 | 4,538 | -9% (-25% to +7%) |
| Synthetic | combined | 14,699 | 10,662 | 10,779 | 9,665 | -10% (-25% to +4%) |
<!-- end -->

Only for breakdowns in the Mini-Fab is it clearly worth something to know the future. In the synthetic fab with breakdowns, the reference even has a slightly higher mean than dynamic. That is possible for three reasons: its plans are not optimal either; it may not start a run that a breakdown would interrupt, which dynamic may ([details](#what-differs-from-the-protocol)); and without surprises it makes fewer new plans.

## Size of the problem

Changes of dynamic. 20 and 50 lots: 20 seeds. 100 lots: 10 seeds, two scenarios. Without correction for the number of comparisons.

<!-- sizes -->
| Factory | Scenario | Against the rule, 20 lots | Against the rule, 50 lots | Against the rule, 100 lots | Against look-ahead, 20 lots | Against look-ahead, 50 lots | Against look-ahead, 100 lots |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | -69% (-97% to -41%) | -56% (-73% to -40%) | -68% (-88% to -48%) | -48% (-74% to -21%) | -37% (-49% to -26%) | -47% (-68% to -27%) |
| Mini-Fab | busy | -84% (-109% to -60%) | -43% (-53% to -33%) |  | -54% (-82% to -26%) | -20% (-29% to -12%) |  |
| Mini-Fab | bottleneck | -59% (-76% to -41%) | -39% (-50% to -28%) |  | -45% (-58% to -32%) | -32% (-39% to -26%) |  |
| Mini-Fab | breakdowns |  | -40% (-53% to -27%) |  |  | -18% (-31% to -6%) |  |
| Mini-Fab | urgent | -56% (-70% to -43%) | -30% (-39% to -21%) |  | -45% (-61% to -29%) | -16% (-25% to -7%) |  |
| Mini-Fab | combined |  | -31% (-43% to -19%) | -13% (-28% to +1%) |  | -21% (-27% to -14%) | -4% (-17% to +9%) |
| Synthetic | normal | -91% (-173% to -9%) | -42% (-57% to -26%) | -38% (-57% to -19%) | -80% (-146% to -13%) | -21% (-28% to -14%) | -12% (-20% to -5%) |
| Synthetic | busy | -84% (-148% to -19%) | -34% (-49% to -19%) |  | -66% (-137% to +6%) | -8% (-10% to -5%) |  |
| Synthetic | bottleneck | -97% (-135% to -58%) | -39% (-49% to -28%) |  | -91% (-147% to -35%) | -9% (-11% to -7%) |  |
| Synthetic | breakdowns | -59% (-107% to -12%) | -26% (-39% to -14%) |  | -46% (-84% to -8%) | -17% (-25% to -8%) |  |
| Synthetic | urgent | -82% (-122% to -42%) | -36% (-52% to -20%) |  | -63% (-109% to -17%) | -14% (-20% to -8%) |  |
| Synthetic | combined | -59% (-90% to -29%) | -25% (-35% to -16%) | -19% (-28% to -10%) | -38% (-65% to -10%) | -4% (-11% to +4%) | -8% (-18% to +3%) |
<!-- end -->

Weighted tardiness with 20 lots:

<!-- small -->
| Factory | Scenario | FIFO | SPT | EDD | CR | ATC | look-ahead | plan-order | plan-priority | dynamic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 2,253 | 2,337 | 1,329 | 1,001 | 776 | 455 | **238** |  | **238** |
| Mini-Fab | busy | 2,830 | 2,959 | 1,391 | 1,348 | 1,913 | 657 | **300** |  | **300** |
| Mini-Fab | bottleneck | 7,216 | 8,192 | 3,359 | 3,550 | 3,274 | 2,453 | **1,353** |  | **1,353** |
| Mini-Fab | urgent | 5,660 | 6,024 | 4,866 | 4,868 | 4,717 | 3,754 | 15,332 | 5,103 | **2,060** |
| Synthetic | normal | 428 | 472 | 224 | 133 | 156 | 67 | **14** |  | **14** |
| Synthetic | busy | 554 | 608 | 538 | 309 | 247 | 118 | **41** |  | **41** |
| Synthetic | bottleneck | 754 | 687 | 490 | 290 | 433 | 107 | **10** |  | **10** |
| Synthetic | breakdowns | 820 | 1,060 | 497 | 523 | 394 | 296 | 3,329 | 443 | **160** |
| Synthetic | urgent | 1,163 | 1,185 | 1,260 | 1,088 | 867 | 424 | 5,567 | 847 | **157** |
| Synthetic | combined | 2,425 | 2,310 | 2,507 | 2,067 | 2,142 | 1,393 | 8,356 | 2,395 | **868** |
<!-- end -->

With 100 lots:

<!-- large -->
| Factory | Scenario | FIFO | SPT | EDD | CR | ATC | look-ahead | plan-order | plan-priority | dynamic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 18,360 | 16,920 | 11,193 | 8,640 | 9,189 | 5,607 | **2,945** |  | **2,945** |
| Mini-Fab | combined | 64,089 | 56,110 | 56,115 | 59,026 | 51,487 | 46,453 | 480,949 | 56,262 | **44,604** |
| Synthetic | normal | 12,502 | 19,272 | 10,457 | 8,374 | 6,619 | 4,676 | **4,093** |  | **4,093** |
| Synthetic | combined | 60,399 | 70,863 | 56,689 | 59,969 | 51,964 | 45,807 | 280,934 | 57,566 | **42,277** |
<!-- end -->

- **20 lots:** the largest gains in percent, but from a low level. In the synthetic fab, normal, 156 becomes 14, because the busiest group has only about half of its full load.
- **100 lots, normal:** the gain stays, with 68% and 38% against the rule.
- **100 lots, combined:** the gain is smaller. In the Mini-Fab the interval contains 0 (-28% to +1%), and in both factories the part of the solver is not certain.
- **An interval that goes below -100% is not possible in reality.** The formula is symmetric, and a few problems with much tardiness dominate the mean. The direction can be trusted more than the borders.

## Delivery and cycle time

Rule / look-ahead / dynamic, 50 lots.

<!-- delivery -->
| Factory | Scenario | Rule | Lots on time | Mean tardiness, minutes | Largest tardiness, hours | Mean cycle time, hours | 95th percentile, hours | Flow factor | Makespan, hours |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | ATC | 66% / 69% / 77% | 75 / 51 / 34 | 11.2 / 9.1 / 7.5 | 28.8 / 28.0 / 27.4 | 39.4 / 38.1 / 37.9 | 2.04 / 1.99 / 1.94 | 112.0 / 110.0 / 109.5 |
| Mini-Fab | busy | ATC | 51% / 57% / 63% | 161 / 112 / 91 | 17.2 / 14.7 / 13.7 | 31.5 / 30.8 / 30.5 | 45.5 / 43.3 / 41.7 | 2.24 / 2.18 / 2.17 | 102.6 / 105.0 / 105.7 |
| Mini-Fab | bottleneck | ATC | 31% / 34% / 49% | 266 / 226 / 166 | 19.7 / 16.2 / 15.2 | 34.7 / 33.7 / 32.4 | 48.1 / 45.7 / 44.3 | 2.46 / 2.40 / 2.30 | 144.1 / 142.3 / 143.3 |
| Mini-Fab | breakdowns | ATC | 63% / 62% / 70% | 97 / 71 / 59 | 12.6 / 9.3 / 9.5 | 29.6 / 28.8 / 28.7 | 39.5 / 39.1 / 39.7 | 2.10 / 2.05 / 2.04 | 109.7 / 111.1 / 112.6 |
| Mini-Fab | urgent | ATC | 47% / 50% / 53% | 212 / 169 / 145 | 23.3 / 18.3 / 17.6 | 30.8 / 30.4 / 30.3 | 44.5 / 41.9 / 41.3 | 2.19 / 2.16 / 2.15 | 111.5 / 111.4 / 114.9 |
| Mini-Fab | combined | ATC | 43% / 44% / 49% | 272 / 237 / 201 | 24.6 / 23.2 / 22.4 | 32.3 / 31.7 / 31.3 | 46.6 / 45.0 / 44.5 | 2.29 / 2.25 / 2.22 | 112.6 / 113.8 / 116.7 |
| Synthetic | normal | ATC | 70% / 72% / 76% | 29 / 21 / 17 | 4.3 / 3.3 / 2.8 | 20.8 / 20.8 / 20.5 | 28.3 / 28.2 / 27.4 | 1.54 / 1.53 / 1.52 | 56.5 / 56.3 / 56.2 |
| Synthetic | busy | ATC | 53% / 59% / 61% | 66 / 46 / 44 | 6.7 / 5.2 / 5.2 | 22.6 / 22.0 / 22.0 | 30.2 / 29.4 / 29.4 | 1.67 / 1.62 / 1.62 | 54.8 / 54.3 / 54.7 |
| Synthetic | bottleneck | CR | 42% / 50% / 52% | 108 / 87 / 78 | 9.2 / 8.8 / 8.5 | 24.8 / 24.1 / 24.1 | 33.3 / 32.6 / 32.5 | 1.70 / 1.65 / 1.65 | 69.1 / 68.5 / 68.3 |
| Synthetic | breakdowns | ATC | 49% / 48% / 52% | 88 / 72 / 62 | 9.0 / 6.8 / 6.7 | 22.8 / 22.5 / 22.2 | 31.0 / 30.3 / 30.1 | 1.68 / 1.66 / 1.64 | 58.1 / 58.9 / 58.8 |
| Synthetic | urgent | ATC | 49% / 53% / 56% | 90 / 66 / 58 | 8.3 / 6.5 / 6.0 | 22.6 / 22.0 / 21.7 | 31.6 / 30.6 / 30.1 | 1.68 / 1.63 / 1.61 | 59.0 / 58.4 / 58.9 |
| Synthetic | combined | ATC | 34% / 40% / 40% | 193 / 157 / 149 | 15.2 / 12.7 / 12.9 | 25.2 / 24.3 / 24.1 | 36.0 / 35.3 / 34.7 | 1.88 / 1.80 / 1.79 | 61.9 / 61.1 / 61.8 |
<!-- end -->

![Lots on time and mean cycle time](delivery.png)

- **More lots on time:** 3 to 18 percentage points more than with the rule.
- **The latest lot is less late,** by 8% to 34%.
- **Cycle times hardly change:** 1% to 7% shorter. They are not the goal of the optimization.
- **The makespan does not improve:** between 2% shorter and 4% longer. Whoever wants to finish everything as early as possible gains nothing from a planner that optimizes tardiness. The flow factor is the cycle time divided by the raw processing time.

## Load

What the rule reached at the busiest group (the one with the most work with 50 lots, calculated with full batches): work and setups, as a share of the time without maintenance and breakdowns.

<!-- load -->
| Factory | Scenario | Busiest group | Its load, 20 lots | Its load, 50 lots | Its load, 100 lots | Window in days, 50 lots | Breakdowns in the window, 20 lots | Breakdowns in the window, 50 lots | Breakdowns in the window, 100 lots |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | lithography | 86% | 91% | 89% | 3.5 | 0 | 0 | 0 |
| Mini-Fab | busy | lithography | 85% | 95% |  | 3.1 | 0 | 0 |  |
| Mini-Fab | bottleneck | implantation | 96% | 96% |  | 4.7 | 0 | 0 |  |
| Mini-Fab | breakdowns | lithography |  | 91% |  | 3.5 |  | 2.3 (2 to 3) |  |
| Mini-Fab | urgent | lithography | 87% | 93% |  | 3.5 | 0 | 0 |  |
| Mini-Fab | combined | lithography |  | 92% | 92% | 3.5 |  | 2.3 (2 to 3) | 6.4 (5 to 8) |
| Synthetic | normal | lithography | 54% | 85% | 89% | 1.5 | 0 | 0 | 0 |
| Synthetic | busy | lithography | 56% | 87% |  | 1.3 | 0 | 0 |  |
| Synthetic | bottleneck | lithography | 65% | 93% |  | 1.8 | 0 | 0 |  |
| Synthetic | breakdowns | lithography | 55% | 84% |  | 1.5 | 3.3 (1 to 8) | 9.8 (5 to 13) |  |
| Synthetic | urgent | lithography | 55% | 87% |  | 1.5 | 0 | 0 |  |
| Synthetic | combined | lithography | 53% | 84% | 90% | 1.5 | 3.3 (1 to 8) | 9.8 (5 to 13) | 23.2 (20 to 27) |
<!-- end -->

## Flow

Rule / look-ahead / dynamic, 100 lots, from minute 0 to the last planned release.

<!-- flow -->
| Factory | Scenario | Rule | Lots per day | Work in progress | Unfinished at the end of the window | Queue at the busiest group | Wait there, minutes | Lots in a batch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | ATC | 10.5 / 10.6 / 10.6 | 12.7 / 12.6 / 12.2 | 12.5 / 12.1 / 12.0 | 1.68 / 1.84 / 1.76 | 109 / 118 / 113 | 2.63 / 2.64 / 2.65 |
| Mini-Fab | combined | ATC | 11.0 / 11.1 / 11.0 | 16.1 / 16.0 / 15.8 | 16.8 / 16.2 / 17.1 | 2.55 / 2.50 / 2.42 | 156 / 153 / 153 | 2.89 / 2.89 / 2.86 |
| Synthetic | normal | ATC | 20.7 / 20.7 / 20.9 | 18.2 / 18.1 / 17.9 | 19.4 / 19.3 / 18.8 | 2.45 / 2.59 / 2.41 | 60 / 63 / 58 | 2.04 / 2.02 / 2.04 |
| Synthetic | combined | ATC | 19.8 / 20.0 / 20.2 | 23.8 / 23.5 / 23.2 | 30.9 / 30.3 / 29.4 | 5.39 / 5.12 / 5.13 | 146 / 140 / 137 | 2.38 / 2.33 / 2.32 |
<!-- end -->

![Lots that wait at the busiest group](queue.png)

**Not a steady state everywhere.** In the synthetic fab, scenario combined, the factory still fills up during the whole window. The numbers compare methods over the same time, and would be others over a longer one.

Use of every machine group, as a share of the window. All methods get the same lots in the same time, so large differences are not possible.

<!-- utilization -->
| Factory | Scenario | Rule | Group (bottleneck by calculation in bold) | Work and setups | Only setups | Maintenance and repairs |
| --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | ATC | diffusion | 84.3% / 84.2% / 84.2% | 0.0% / 0.0% / 0.0% | 5.3% |
| Mini-Fab | normal | ATC | implantation | 52.4% / 52.5% / 52.4% | 0.0% / 0.0% / 0.0% | 16.6% |
| Mini-Fab | normal | ATC | **lithography** | 85.7% / 86.1% / 85.0% | 7.9% / 8.1% / 6.8% | 4.3% |
| Mini-Fab | combined | ATC | diffusion | 81.5% / 81.6% / 82.3% | 0.0% / 0.0% / 0.0% | 5.3% |
| Mini-Fab | combined | ATC | implantation | 55.8% / 55.6% / 55.4% | 0.0% / 0.0% / 0.0% | 26.0% |
| Mini-Fab | combined | ATC | **lithography** | 87.8% / 88.0% / 87.9% | 5.2% / 5.8% / 6.1% | 4.3% |
| Synthetic | normal | ATC | **lithography** | 85.2% / 86.3% / 86.1% | 10.2% / 11.2% / 10.8% | 4.3% |
| Synthetic | normal | ATC | cleaning | 68.9% / 69.1% / 69.2% | 0.0% / 0.0% / 0.0% | 4.3% |
| Synthetic | normal | ATC | deposition | 61.4% / 61.6% / 61.7% | 0.0% / 0.0% / 0.0% | 4.3% |
| Synthetic | normal | ATC | thermal | 89.8% / 90.9% / 90.0% | 0.0% / 0.0% / 0.0% | 4.3% |
| Synthetic | normal | ATC | etching | 68.1% / 68.4% / 68.6% | 0.0% / 0.0% / 0.0% | 4.3% |
| Synthetic | normal | ATC | inspection | 48.2% / 48.5% / 48.6% | 0.0% / 0.0% / 0.0% | 3.7% |
| Synthetic | combined | ATC | **lithography** | 82.9% / 83.5% / 83.7% | 8.3% / 9.0% / 8.8% | 8.2% |
| Synthetic | combined | ATC | cleaning | 72.0% / 72.1% / 72.0% | 0.0% / 0.0% / 0.0% | 8.3% |
| Synthetic | combined | ATC | deposition | 61.7% / 62.1% / 61.8% | 0.0% / 0.0% / 0.0% | 7.7% |
| Synthetic | combined | ATC | thermal | 82.0% / 83.7% / 84.6% | 0.0% / 0.0% / 0.0% | 6.3% |
| Synthetic | combined | ATC | etching | 67.5% / 67.6% / 67.9% | 0.0% / 0.0% / 0.0% | 6.9% |
| Synthetic | combined | ATC | inspection | 48.0% / 48.1% / 48.2% | 0.0% / 0.0% / 0.0% | 7.5% |
<!-- end -->

The bottleneck is calculated from the work of the lots with full batches. In the synthetic fab the furnaces run with only about two of three lots, so in normal they are busy for even more of the time (90%) than lithography (85%). Queues and waiting times are shown for lithography.

**Better scheduling creates no capacity.** Throughput differs by at most 2%, and work in progress, utilization and the queue at the busiest group are almost the same. The gain comes from the order: which lot waits, and which one is late.

## Disruptions

The lots of "normal" with breakdowns, urgent lots, or both. The column "Ordinary lots in normal" is the same method on the same lots without the disruption. Each scenario has its own [settings of the rules](#settings-of-the-rules), but that explains little: if ATC keeps the settings of normal, the weighted tardiness of the ordinary lots with the disruption is between 7% lower and 3% higher than in this table.

<!-- disruptions -->
| Factory | Scenario | Method | Weighted tardiness | Ordinary lots in "normal" | Ordinary lots here | Urgent lots | Urgent lots on time | Minutes until the queue has recovered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | breakdowns | ATC | 6,742 | 5,087 | 6,742 |  |  | 550 |
| Mini-Fab | breakdowns | look-ahead | 4,944 | 3,544 | 4,944 |  |  | 618 |
| Mini-Fab | breakdowns | plan-order | 35,066 | 2,216 | 35,066 |  |  | 801 |
| Mini-Fab | breakdowns | plan-priority | 8,937 |  | 8,937 |  |  | 614 |
| Mini-Fab | breakdowns | dynamic | 4,041 | 2,216 | 4,041 |  |  | 660 |
| Mini-Fab | urgent | ATC | 18,070 | 5,087 | 14,529 | 3,542 | 38% |  |
| Mini-Fab | urgent | look-ahead | 15,164 | 3,544 | 12,400 | 2,764 | 49% |  |
| Mini-Fab | urgent | plan-order | 91,452 | 2,216 | 89,202 | 2,250 | 50% |  |
| Mini-Fab | urgent | plan-priority | 21,103 |  | 17,940 | 3,164 | 36% |  |
| Mini-Fab | urgent | dynamic | 12,686 | 2,216 | 10,378 | 2,308 | 52% |  |
| Mini-Fab | combined | ATC | 23,007 | 5,087 | 18,897 | 4,110 | 35% | 758 |
| Mini-Fab | combined | look-ahead | 19,905 | 3,544 | 16,356 | 3,548 | 39% | 708 |
| Mini-Fab | combined | plan-order | 110,481 | 2,216 | 107,402 | 3,078 | 50% | 784 |
| Mini-Fab | combined | plan-priority | 26,241 |  | 21,644 | 4,597 | 35% | 706 |
| Mini-Fab | combined | dynamic | 15,796 | 2,216 | 13,502 | 2,294 | 49% | 729 |
| Synthetic | breakdowns | ATC | 5,444 | 2,052 | 5,444 |  |  | 186 |
| Synthetic | breakdowns | look-ahead | 4,810 | 1,513 | 4,810 |  |  | 192 |
| Synthetic | breakdowns | plan-order | 40,520 | 1,198 | 40,520 |  |  | 262 |
| Synthetic | breakdowns | plan-priority | 6,263 |  | 6,263 |  |  | 195 |
| Synthetic | breakdowns | dynamic | 4,015 | 1,198 | 4,015 |  |  | 185 |
| Synthetic | urgent | ATC | 7,082 | 2,052 | 6,457 | 626 | 78% |  |
| Synthetic | urgent | look-ahead | 5,262 | 1,513 | 4,852 | 410 | 79% |  |
| Synthetic | urgent | plan-order | 37,816 | 1,198 | 37,250 | 566 | 86% |  |
| Synthetic | urgent | plan-priority | 8,459 |  | 7,720 | 740 | 78% |  |
| Synthetic | urgent | dynamic | 4,547 | 1,198 | 4,184 | 363 | 82% |  |
| Synthetic | combined | ATC | 13,888 | 2,052 | 12,730 | 1,158 | 64% | 224 |
| Synthetic | combined | look-ahead | 10,775 | 1,513 | 9,741 | 1,034 | 64% | 212 |
| Synthetic | combined | plan-order | 56,311 | 1,198 | 55,513 | 798 | 79% | 298 |
| Synthetic | combined | plan-priority | 14,265 |  | 13,038 | 1,226 | 59% | 213 |
| Synthetic | combined | dynamic | 10,365 | 1,198 | 9,275 | 1,090 | 66% | 227 |
<!-- end -->

**Urgent lots are not treated in the same way.** The rules always put them first. For the solver they are lots with a weight of 10, so it may let one wait if that helps the total. The two columns for urgent lots show what came out.

- **No method absorbs urgent lots.** With them, the ordinary lots of dynamic have 3.5 to 4.7 times the weighted tardiness they had without. It is still the lowest of all methods.
- **Urgent lots:** dynamic has less weighted tardiness than the rule in all four rows, but only in the Mini-Fab is it more than chance (-35% and -44%, 95% intervals without 0). Even there, only about half of them are on time.
- **The queue does not recover faster.** After a breakdown, dynamic needs between 4% less and 20% more time than the rule until the queue is as short as before.

## Stability of the plans

<!-- stability -->
| Factory | Scenario | Plans, look-ahead | Moved to another machine | Change of the start, minutes | Plans, dynamic | Moved to another machine | Change of the start, minutes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 14.2 | 4% | 26 | 14.1 | 6% | 41 |
| Mini-Fab | busy | 13.6 | 7% | 55 | 13.6 | 8% | 61 |
| Mini-Fab | bottleneck | 18.4 | 1% | 23 | 18.4 | 3% | 40 |
| Mini-Fab | breakdowns | 16.8 | 9% | 57 | 16.9 | 10% | 72 |
| Mini-Fab | urgent | 16.6 | 13% | 93 | 16.9 | 13% | 98 |
| Mini-Fab | combined | 19.6 | 14% | 106 | 20.1 | 16% | 124 |
| Synthetic | normal | 7.6 | 11% | 17 | 7.5 | 16% | 22 |
| Synthetic | busy | 7.2 | 12% | 23 | 7.3 | 15% | 27 |
| Synthetic | bottleneck | 9.0 | 20% | 59 | 9.0 | 22% | 61 |
| Synthetic | breakdowns | 32.1 | 24% | 40 | 32.1 | 26% | 43 |
| Synthetic | urgent | 9.9 | 28% | 52 | 10.1 | 31% | 57 |
| Synthetic | combined | 37.4 | 26% | 51 | 37.6 | 28% | 54 |
<!-- end -->

On average, a new plan moves 3% to 31% of the operations that have not started yet to another machine, depending on the scenario. About a quarter of the plans move nothing, and single ones move up to 67%. In a real factory that would be a cost, and nothing in the goal of the optimization prevents it.

![The plan before and after a breakdown](rescheduling.png)

## The solver in the experiments

Only dynamic in the main comparison (50 lots, 20 seeds). The median gap and the median seconds are calculated for each problem first, and the table shows the median of the 20 problems. Gap: distance between the plan and the proven bound, as a share of the plan. 100% means that no bound above 0 was proven.

<!-- solver -->
| Factory | Scenario | Plans | Solver better than every projection | Proven best for its window | CP-SAT alone found no schedule | Median gap | Median seconds for a plan | Longest | Impossible answers | Stopped by the clock |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 282 | 69% | 32% | 66% | 67% | 6.1 | 16.7 | 0 | 0 |
| Mini-Fab | busy | 271 | 64% | 21% | 66% | 74% | 6.2 | 20.9 | 0 | 0 |
| Mini-Fab | bottleneck | 368 | 64% | 22% | 45% | 70% | 4.9 | 15.9 | 0 | 0 |
| Mini-Fab | breakdowns | 337 | 77% | 25% | 65% | 70% | 6.2 | 18.2 | 0 | 0 |
| Mini-Fab | urgent | 339 | 69% | 16% | 71% | 71% | 6.2 | 19.5 | 0 | 0 |
| Mini-Fab | combined | 403 | 71% | 15% | 70% | 68% | 6.3 | 21.6 | 0 | 0 |
| Synthetic | normal | 151 | 62% | 29% | 66% | 100% | 3.6 | 9.8 | 0 | 0 |
| Synthetic | busy | 146 | 53% | 18% | 60% | 100% | 3.6 | 11.5 | 0 | 0 |
| Synthetic | bottleneck | 180 | 51% | 20% | 67% | 100% | 3.7 | 13.3 | 0 | 0 |
| Synthetic | breakdowns | 642 | 60% | 18% | 65% | 100% | 3.5 | 8.7 | 0 | 0 |
| Synthetic | urgent | 201 | 52% | 16% | 74% | 100% | 3.8 | 10.6 | 0 | 0 |
| Synthetic | combined | 753 | 54% | 15% | 72% | 100% | 3.9 | 19.3 | 0 | 0 |
<!-- end -->

**Good plans, but mostly without proof.** In 51% to 77% of the plannings, the solver found something better than every simulated rule. Only 15% to 32% of the plans were proven to be the best ones for their window, and the median gap to the proven bound is 67% to 100%. How far the others are from the optimum is unknown. No answer contradicted a schedule that exists, and the clock stopped none.

**In 66% of the plannings, CP-SAT found no schedule of its own** for the complete problem within its 20% of the work (status UNKNOWN in plans.csv.gz). There, every improvement comes from the neighbourhood search, which found a better plan in 65% of these cases. The other states: OPTIMAL is proven for the window, FEASIBLE is a schedule without proof, and an empty one means that nothing was left to plan.

## Solver times

Measured separately on a quiet computer. "Work" is the deterministic time of CP-SAT, which does not depend on the speed of the computer. The experiments use 2 units. "Against the best rule" is the change of the weighted tardiness inside the planning problem.

<!-- timing -->
| Factory | Operations | work 0.5: seconds | work 0.5: against the best rule | work 0.5: gap | work 2: seconds | work 2: against the best rule | work 2: gap | work 8: seconds | work 8: against the best rule | work 8: gap | CP-SAT alone, work 2: seconds | CP-SAT alone, work 2: against the best rule | CP-SAT alone, work 2: gap | eight workers: seconds | eight workers: against the best rule | eight workers: gap |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | 10 | 0.0 | -15% | 0% | 0.0 | -15% | 0% | 0.0 | -15% | 0% | 0.0 | -15% | 0% | 0.0 | -15% | 0% |
| Synthetic | 10 | 0.0 | 0% | 0% | 0.0 | 0% | 0% | 0.0 | 0% | 0% | 0.0 | 0% | 0% | 0.0 | 0% | 0% |
| Mini-Fab | 25 | 0.1 | -34% | 0% | 0.1 | -34% | 0% | 0.1 | -34% | 0% | 0.1 | -34% | 0% | 0.1 | -34% | 0% |
| Synthetic | 25 | 0.2 | -14% | 0% | 0.2 | -14% | 0% | 0.2 | -14% | 0% | 0.2 | -14% | 0% | 0.2 | -14% | 0% |
| Mini-Fab | 50 | 0.5 | -34% | 48% | 1.6 | -39% | 36% | 9.3 | -44% | 36% | 3.1 | 0% | 78% | 1.6 | -47% | 0% |
| Synthetic | 50 | 0.4 | -53% | 0% | 1.5 | -53% | 0% | 5.9 | -53% | 0% | 1.5 | -53% | 0% | 1.5 | -53% | 0% |
| Mini-Fab | 100 | 1.2 | -15% | 100% | 3.6 | -27% | 100% | 11.9 | -55% | 100% | 4.3 | 0% | 100% | 4.1 | -37% | 100% |
| Synthetic | 100 | 0.9 | -26% | 58% | 2.4 | -27% | 57% | 8.3 | -43% | 17% | 2.9 | 0% | 71% | 2.6 | -43% | 7% |
| Mini-Fab | 200 | 1.4 | -10% | 100% | 5.4 | -14% | 79% | 20.6 | -22% | 74% | 15.1 | 0% | 81% | 5.9 | 0% | 81% |
| Synthetic | 200 | 0.9 | -2% | 100% | 2.6 | -17% | 70% | 10.3 | -51% | 50% | 3.3 | 0% | 76% | 3.1 | -40% | 76% |
| Mini-Fab | 400 | 2.0 | 0% | 100% | 5.2 | -2% | 100% | 17.9 | -6% | 88% | 12.9 | 0% | 89% | 5.2 | 0% | 100% |
| Synthetic | 400 | 1.3 | -2% | 100% | 3.6 | -4% | 100% | 13.7 | -10% | 100% | 4.3 | 0% | 100% | 3.6 | 0% | 100% |
<!-- end -->

![Time, quality and gap by the number of operations](solver.png)

- **Up to 25 operations:** every setting proves the optimum in at most 0.2 seconds.
- **From 100 operations on, CP-SAT alone with one worker improved none of 18 problems.** With the neighbourhood search of this project and the same work, all 18 became better.
- **The larger the problem, the smaller the gain:** with "work 2", 27% at 100 operations, 14% to 17% at 200, and 2% to 4% at 400. This fits the limit of 240 operations for each plan, which was fixed before the final runs together with the longer window.
- **Eight workers** were better in the same time at 50 and 100 operations, mixed at 200, and improved nothing at 400. Their answers cannot be repeated exactly, so the experiments use one worker.
- **In the main comparison,** a new plan took 3.5 to 6.3 seconds (medians), and at most 22. With four times the work it took up to 31.

## Hidden processing times

The real times differ from the planned ones, and no method knows it. Seeds 1 to 10 in every row.

<!-- hidden -->
| Factory | Scenario | Change | Rule | Its weighted tardiness | look-ahead | dynamic | dynamic against the rule | dynamic against look-ahead |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | as in the main comparison | ATC | 5,378 | 3,215 | 2,064 | -62% (-85% to -39%) | -36% (-50% to -21%) |
| Mini-Fab | normal | hidden times up to 10% off | ATC | 5,552 | 4,058 | 3,520 | -37% (-58% to -15%) | -13% (-26% to 0%) |
| Mini-Fab | normal | hidden times up to 25% off | ATC | 5,628 | 4,647 | 4,566 | -19% (-51% to +13%) | -2% (-12% to +9%) |
| Mini-Fab | combined | as in the main comparison | ATC | 24,805 | 20,127 | 15,243 | -39% (-58% to -19%) | -24% (-33% to -15%) |
| Mini-Fab | combined | hidden times up to 10% off | ATC | 25,932 | 22,522 | 19,246 | -26% (-42% to -10%) | -15% (-28% to -1%) |
| Mini-Fab | combined | hidden times up to 25% off | ATC | 26,542 | 29,368 | 26,944 | +2% (-25% to +28%) | -8% (-24% to +7%) |
| Synthetic | normal | as in the main comparison | ATC | 2,396 | 1,860 | 1,556 | -35% (-50% to -20%) | -16% (-25% to -8%) |
| Synthetic | normal | hidden times up to 10% off | ATC | 2,607 | 3,042 | 2,592 | -1% (-21% to +20%) | -15% (-33% to +3%) |
| Synthetic | normal | hidden times up to 25% off | ATC | 2,981 | 6,320 | 5,731 | +92% (+49% to +136%) | -9% (-21% to +3%) |
| Synthetic | combined | as in the main comparison | ATC | 14,699 | 10,662 | 10,779 | -27% (-43% to -10%) | +1% (-11% to +14%) |
| Synthetic | combined | hidden times up to 10% off | ATC | 14,239 | 11,837 | 11,149 | -22% (-36% to -8%) | -6% (-15% to +3%) |
| Synthetic | combined | hidden times up to 25% off | ATC | 15,606 | 16,293 | 14,253 | -9% (-18% to +1%) | -13% (-20% to -5%) |
<!-- end -->

![Change against the best rule with hidden times](hidden.png)

**This is the most important limit of the method.**

- **Up to 10% off:** three of four gains remain (22% to 37%). In the synthetic fab, normal, nothing is left.
- **Up to 25% off: no gain is certain any more, and one becomes a large loss.** In the synthetic fab, normal, dynamic has 92% *more* weighted tardiness than ATC (+49% to +136%).
- **The problem is following a plan, and not the solver.** look-ahead loses in the same way. A rule decides in every moment with what is really there. A plan fixes the order for up to eight hours, and small delays add up.
- **The age of the plans matters.** In combined, the synthetic fab gets about five times as many new plans, because of its breakdowns, and there the loss does not appear. A first check with look-ahead on these ten problems, in a review of this page, pointed in the same direction: with a plan every hour, its weighted tardiness in the synthetic fab, normal, was 2,798 against 2,981 with ATC. These runs are not published. To confirm it on new problems, there was one more experiment:

### More frequent plans

**Added after the results were known.** The question, the methods and the new problems (seeds 21 to 30, used nowhere else) were [written down](../../benchmarks/matrix.py) and pushed before these runs. The real times are up to 25% off. look-ahead ran in all four cases, and dynamic only where the loss was, because hourly plans take much more computing time. Ten problems in each row, 95% intervals without correction.

<!-- hourly -->
| Factory | Scenario | Method | Rule | Its weighted tardiness | A plan every 8 hours | A plan every hour | Every 8 hours against the rule | Every hour against the rule | Every hour against every 8 hours |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | look-ahead | ATC | 7,028 | 7,436 | 5,574 | +6% (-28% to +39%) | -21% (-32% to -9%) | -25% (-53% to +3%) |
| Mini-Fab | combined | look-ahead | ATC | 27,481 | 26,604 | 21,898 | -3% (-10% to +4%) | -20% (-29% to -12%) | -18% (-26% to -9%) |
| Synthetic | normal | look-ahead | ATC | 3,390 | 6,534 | 3,235 | +93% (+17% to +169%) | -5% (-38% to +29%) | -50% (-87% to -14%) |
| Synthetic | combined | look-ahead | ATC | 19,866 | 18,766 | 16,535 | -6% (-21% to +10%) | -17% (-33% to -1%) | -12% (-28% to +4%) |
| Synthetic | normal | dynamic | ATC | 3,390 | 6,392 | 3,322 | +89% (+12% to +166%) | -2% (-32% to +28%) | -48% (-92% to -4%) |
<!-- end -->

- **The loss was no accident.** With a plan every eight hours it came back on the new problems: +89% with dynamic, +93% with look-ahead.
- **With a plan every hour the large loss is gone,** with dynamic (-2%) and with look-ahead (-5%). That is not a gain, and it does not prove that nothing is lost: the intervals reach from -32% to +28% and from -38% to +29%.
- **In the other three cases, look-ahead with hourly plans is better than the rule,** by 17% to 21%. With a plan every eight hours it is not.
- **The solver adds nothing visible here.** With hourly plans, dynamic has 3,322 and look-ahead 3,235.
- **The price:** 58 instead of 8 plans for a problem, and 217 instead of 30 seconds of computing.
- **Not tested:** dynamic with hourly plans in the other three cases, and hourly plans with exact times.

## Sensitivity

Scenario combined, one change at a time. Only seeds 1 to 5 in every row, so the intervals are wide.

<!-- sensitivity -->
| Factory | Scenario | Change | Rule | Its weighted tardiness | look-ahead | dynamic | dynamic against the rule | dynamic against look-ahead |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | combined | as in the main comparison | ATC | 22,979 | 19,590 | 15,843 | -31% (-56% to -6%) | -19% (-39% to +1%) |
| Mini-Fab | combined | breakdowns destroy the work | ATC | 23,035 | 18,228 | 14,731 | -36% (-64% to -8%) | -19% (-37% to -1%) |
| Mini-Fab | combined | due dates 20% earlier | ATC | 36,313 | 32,005 | 34,098 | -6% (-22% to +9%) | +7% (-14% to +27%) |
| Mini-Fab | combined | due dates 20% later | ATC | 12,415 | 10,220 | 5,959 | -52% (-102% to -2%) | -42% (-82% to -1%) |
| Mini-Fab | combined | arrivals of 70% | ATC | 14,880 | 14,455 | 10,587 | -29% (-53% to -5%) | -27% (-42% to -11%) |
| Mini-Fab | combined | arrivals of 90% | ATC | 31,110 | 26,920 | 22,797 | -27% (-45% to -9%) | -15% (-28% to -3%) |
| Mini-Fab | combined | twice as many breakdowns | ATC | 23,329 | 20,883 | 15,551 | -33% (-58% to -9%) | -26% (-39% to -12%) |
| Mini-Fab | combined | a quarter of the solver's work | ATC | 22,979 | 19,590 | 17,569 | -24% (-40% to -7%) | -10% (-27% to +7%) |
| Mini-Fab | combined | four times the solver's work | ATC | 22,979 | 19,590 | 16,758 | -27% (-58% to +4%) | -14% (-40% to +11%) |
| Mini-Fab | combined | planning twice as often | ATC | 22,979 | 19,324 | 14,980 | -35% (-59% to -10%) | -22% (-40% to -5%) |
| Mini-Fab | combined | planning half as often | ATC | 22,979 | 19,337 | 14,904 | -35% (-65% to -5%) | -23% (-44% to -2%) |
| Synthetic | combined | as in the main comparison | ATC | 13,248 | 9,193 | 10,266 | -23% (-49% to +4%) | +12% (-13% to +37%) |
| Synthetic | combined | breakdowns destroy the work | ATC | 12,424 | 9,630 | 8,387 | -32% (-61% to -4%) | -13% (-29% to +3%) |
| Synthetic | combined | due dates 20% earlier | ATC | 26,034 | 21,432 | 20,952 | -20% (-33% to -6%) | -2% (-10% to +6%) |
| Synthetic | combined | due dates 20% later | ATC | 4,363 | 3,448 | 2,876 | -34% (-94% to +26%) | -17% (-31% to -2%) |
| Synthetic | combined | arrivals of 70% | ATC | 7,327 | 6,770 | 5,895 | -20% (-60% to +21%) | -13% (-44% to +18%) |
| Synthetic | combined | arrivals of 90% | ATC | 19,115 | 13,888 | 13,012 | -32% (-49% to -15%) | -6% (-23% to +11%) |
| Synthetic | combined | twice as many breakdowns | ATC | 17,894 | 13,143 | 13,545 | -24% (-54% to +5%) | +3% (-20% to +26%) |
| Synthetic | combined | a quarter of the solver's work | ATC | 13,248 | 9,193 | 9,637 | -27% (-64% to +10%) | +5% (-22% to +31%) |
| Synthetic | combined | four times the solver's work | ATC | 13,248 | 9,193 | 9,531 | -28% (-52% to -4%) | +4% (-34% to +42%) |
| Synthetic | combined | planning twice as often | ATC | 13,248 | 9,126 | 9,049 | -32% (-58% to -6%) | -1% (-37% to +36%) |
| Synthetic | combined | planning half as often | ATC | 13,248 | 9,193 | 10,224 | -23% (-49% to +3%) | +11% (-14% to +37%) |
<!-- end -->

- **The mean of dynamic is below the rule in all 22 rows,** by 6% to 52%. With five problems, the interval is completely below 0 in only 14 of them.
- **Earlier due dates** leave almost nothing in the Mini-Fab (-6%, -22% to +9%), but 20% in the synthetic fab, where even fewer lots are on time. So late lots alone do not explain it, and with five problems it can be chance.
- **With exact processing times, more work for the solver or a plan every four hours show no clear effect.** The differences between these rows are smaller than their intervals. With wrong times, [frequent plans matter](#more-frequent-plans).

## Settings of the rules

From the pilot: ten seeds, 50 and 100 lots.

<!-- rules -->
| Factory | Scenario | Rule (best one in bold) | Patience before a setup, minutes | Patience for a fuller batch, minutes | Heavy lots first | ATC: look-ahead / flow factor |
| --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | FIFO | 720 | 480 | yes |  |
| Mini-Fab | normal | SPT | 0 | 480 | yes |  |
| Mini-Fab | normal | EDD | 720 | 0 | no |  |
| Mini-Fab | normal | CR | 0 | 120 | no |  |
| Mini-Fab | normal | **ATC** | 0 | 0 | no | 1 / 1 |
| Mini-Fab | busy | FIFO | no limit | no limit | yes |  |
| Mini-Fab | busy | SPT | 0 | no limit | yes |  |
| Mini-Fab | busy | EDD | 0 | 0 | no |  |
| Mini-Fab | busy | CR | no limit | 0 | no |  |
| Mini-Fab | busy | **ATC** | 0 | no limit | no | 3 / 1 |
| Mini-Fab | bottleneck | FIFO | 240 | 480 | yes |  |
| Mini-Fab | bottleneck | SPT | 0 | 240 | yes |  |
| Mini-Fab | bottleneck | EDD | 720 | 0 | no |  |
| Mini-Fab | bottleneck | CR | 0 | 0 | no |  |
| Mini-Fab | bottleneck | **ATC** | 0 | 0 | no | 1 / 1 |
| Mini-Fab | breakdowns | FIFO | 720 | 480 | yes |  |
| Mini-Fab | breakdowns | SPT | 0 | 480 | yes |  |
| Mini-Fab | breakdowns | EDD | 720 | 0 | no |  |
| Mini-Fab | breakdowns | CR | 0 | 120 | no |  |
| Mini-Fab | breakdowns | **ATC** | 0 | 480 | no | 1 / 2 |
| Mini-Fab | urgent | FIFO | 720 | no limit | yes |  |
| Mini-Fab | urgent | SPT | 0 | no limit | yes |  |
| Mini-Fab | urgent | EDD | 0 | no limit | no |  |
| Mini-Fab | urgent | CR | no limit | no limit | no |  |
| Mini-Fab | urgent | **ATC** | no limit | no limit | no | 3 / 1 |
| Mini-Fab | combined | FIFO | 720 | no limit | yes |  |
| Mini-Fab | combined | SPT | 720 | no limit | yes |  |
| Mini-Fab | combined | EDD | 0 | no limit | yes |  |
| Mini-Fab | combined | CR | 720 | no limit | no |  |
| Mini-Fab | combined | **ATC** | 720 | no limit | no | 3 / 2 |
| Synthetic | normal | FIFO | no limit | 120 | yes |  |
| Synthetic | normal | SPT | 120 | 120 | yes |  |
| Synthetic | normal | EDD | 360 | 0 | no |  |
| Synthetic | normal | CR | 0 | 0 | no |  |
| Synthetic | normal | **ATC** | no limit | 0 | no | 1 / 1 |
| Synthetic | busy | FIFO | no limit | 120 | yes |  |
| Synthetic | busy | SPT | 360 | 120 | yes |  |
| Synthetic | busy | EDD | no limit | 480 | no |  |
| Synthetic | busy | CR | no limit | 120 | no |  |
| Synthetic | busy | **ATC** | 360 | 0 | no | 1 / 1 |
| Synthetic | bottleneck | FIFO | no limit | no limit | no |  |
| Synthetic | bottleneck | SPT | 360 | 120 | yes |  |
| Synthetic | bottleneck | EDD | no limit | 120 | no |  |
| Synthetic | bottleneck | **CR** | no limit | 120 | no |  |
| Synthetic | bottleneck | ATC | no limit | no limit | no | 3 / 1 |
| Synthetic | breakdowns | FIFO | 360 | 120 | yes |  |
| Synthetic | breakdowns | SPT | 360 | 480 | yes |  |
| Synthetic | breakdowns | EDD | no limit | 0 | no |  |
| Synthetic | breakdowns | CR | no limit | 0 | no |  |
| Synthetic | breakdowns | **ATC** | no limit | 0 | no | 3 / 1 |
| Synthetic | urgent | FIFO | no limit | 0 | no |  |
| Synthetic | urgent | SPT | 360 | 480 | yes |  |
| Synthetic | urgent | EDD | no limit | 120 | no |  |
| Synthetic | urgent | CR | no limit | 120 | no |  |
| Synthetic | urgent | **ATC** | no limit | 0 | no | 1 / 1 |
| Synthetic | combined | FIFO | no limit | 120 | yes |  |
| Synthetic | combined | SPT | 360 | no limit | yes |  |
| Synthetic | combined | EDD | no limit | 120 | yes |  |
| Synthetic | combined | CR | no limit | 120 | yes |  |
| Synthetic | combined | **ATC** | no limit | 120 | no | 3 / 1 |
<!-- end -->

## Every run

<!-- states -->
| Method | completed | invalid | failed | timed out | out of memory | Impossible answers of the solver | Crashes of the solver |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FIFO | 620 | 0 | 0 | 0 | 0 | 0 | 0 |
| SPT | 620 | 0 | 0 | 0 | 0 | 0 | 0 |
| EDD | 620 | 0 | 0 | 0 | 0 | 0 | 0 |
| CR | 620 | 0 | 0 | 0 | 0 | 0 | 0 |
| ATC | 620 | 0 | 0 | 0 | 0 | 0 | 0 |
| look-ahead | 640 | 0 | 0 | 0 | 0 | 0 | 0 |
| plan-order | 220 | 0 | 0 | 0 | 0 | 0 | 0 |
| plan-priority | 220 | 0 | 0 | 0 | 0 | 0 | 0 |
| dynamic | 660 | 0 | 0 | 0 | 0 | 0 | 0 |
| full-knowledge | 60 | 0 | 0 | 0 | 0 | 0 | 0 |
<!-- end -->

**All 4,900 runs were completed.** None failed, ran out of time or memory, or violated a constraint. The 300 runs of the [follow-up](#more-frequent-plans) are not in this table. They were completed, too.

### Measured memory

The highest `peak_mb` in [runs.csv](runs.csv) is 264. The real need can be higher:

- **Compressed memory is missing.** The value is the resident memory of the process and its children, as `ps` reports it. When memory gets scarce, macOS compresses it, and the compressed part no longer counts. In a check on the same MacBook, `ps` showed only 36 to 82 MB for three processes that had each filled 300 MB.
- **It is read about once a second.** Short peaks can be missed. In 3,530 runs of the rules and of look-ahead the value is 0, because they ended before the first reading. All runs with the solver have a value.

The limit of 3 GB uses the same reading. So "none ran out of memory" means that no run was stopped by this limit. No schedule and no comparison depends on the value.

**One test failed once, probably because of this.** On December 26, 2026, four groups of tests ran at the same time on the MacBook with 8 GB. In one test, a process fills 300 MB and has to be stopped at 200 MB. It was not stopped, ended by itself, and was reported as "failed" instead of "out of memory". The record of that run was not kept. But the test took about a minute longer, as long as this process sleeps, and a monitor that is given too low a value produces the same result. The test passed in all 25 repetitions and in every completed CI run. It was not changed.

## What differs from the protocol

The [protocol](../protocol.md) was on GitHub before the first final run and has not been changed. This is what turned out differently. The first two parts were begun while the final runs were going on, before anybody had looked at a result. Some of their items were added or corrected in a review when the results were known: the fixed plan (its numbers), Mini-Fab with 20 lots, the due dates (their number), full-knowledge, and the measures that are in no table.

**Sentences in the protocol that are wrong or not precise:**

- **"CP-SAT" is more than CP-SAT.** The protocol mentions the project's own neighbourhood search only at the end. It gets 80% of the solver's work, and the gain of "the solver" is the gain of both together.
- **The fixed plan is not "one CP-SAT plan".** It is the whole schedule that dynamic would follow if nothing unexpected happened, calculated at minute 0 with a call of the solver for every 480 simulated minutes. Without surprises it is practically the same as dynamic, but not exactly: in a separate check with the 48 pilot problems without surprises, the fixed plan had 3 and 4 minutes less weighted tardiness in two of them, and the same in the others. These runs are not published.
- **In plan-order, urgent lots go first on every machine and share a furnace only with other urgent lots.** The other methods fill such a batch with ordinary lots. That costs plan-order a part of its result. So the distance to dynamic is not the value of rescheduling alone; plan-priority is the fairer comparison.
- **Mini-Fab, breakdowns and combined, 20 lots** were left out for a reason that is not precise. After 24 hours, the earliest time of a breakdown, these problems are not "nearly over": more than half of the lots are still unfinished. But the first breakdown comes after 39 hours on average, and then only 23% to 30% are left. The last lot has always been released by then, so a recovery cannot be measured. With the rules, the weighted tardiness is the same as without the breakdowns in 10 to 19 of 20 problems.
- **full-knowledge is not only "like dynamic" with more knowledge.** It treats every breakdown as planned maintenance, so no run may start that the breakdown would interrupt. In all other methods the lots stay in the machine, and the work goes on after the repair. For the five rules alone, this makes the weighted tardiness 1% to 14% higher in the synthetic fab and 0% to 4% lower in the Mini-Fab (breakdowns, 50 lots, seeds 1 to 10). So the table probably shows less than the full value of knowing the future, above all in the synthetic fab.
- **Due dates 20% earlier:** about 7% of the ordinary lots in the synthetic fab cannot be on time (17 of 250), not "about a tenth".

**Changes after the start of the final runs.** A second independent review checked the code while the runs were going on. Like all reviews of this project, it was done by AI agents and not by people. It found nothing that changes a schedule. Corrected were:

- **Cycle times** counted a few lots that were inside at minute 0, before their first step. Now they count only lots that came later, as the protocol says. All measures were calculated again from the stored schedules.
- **look-ahead with another planning interval** was missing in the sensitivity analysis. These 20 short runs were added, with the same simulation code. Without them, the interval would have been mixed up with the solver.
- **The share of proven plans** did not count proofs that were completed by the neighbourhood search.
- **The use of every machine group** and the mean tardiness were in the protocol, but in no table. Some measures are still only in the files: the share of ordinary lots on time, the mean and largest tardiness, the waiting time and the makespan separately for ordinary and urgent lots ([runs.csv](runs.csv)), and the number of operations of each planning ([plans.csv.gz](plans.csv.gz)).
- **The validator** did not understand one case that never occurs in the experiments: a run that lasts longer than planned, is paused by maintenance, and is then destroyed by a breakdown. Random tests found it.

**A mistake in the dispatching rules, corrected after the runs.** In a rare case, a furnace waited for a lot that another furnace had just taken. The published runs were made with this mistake, and it changed none of them:

- All 4,460 runs of the rules, look-ahead, dynamic and full-knowledge were followed again with the corrected rule. In dynamic and full-knowledge, every simulated rule was compared at every planning. In one single planning, another plan with the same value could have been the start. That run was repeated with the solver, and its schedule is the same.
- All 440 runs with a fixed plan were calculated again with the corrected rule and the solver. Every schedule is the same. This also shows that the solver repeats its plans exactly on the same computer: 2,083 plannings, without a difference in the result.

**Added after the results were known:** the table [problem by problem](#problem-by-problem), and the runs with [more frequent plans](#more-frequent-plans). The verdicts come only from the planned comparison.

The numbers about full-knowledge, the due dates and the 20 lots of the Mini-Fab in this section, and the one about the settings of normal under [Disruptions](#disruptions), come from `python -m benchmarks.notes`.
