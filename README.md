# Semiconductor Fab Scheduling and Dynamic Rescheduling Optimization

[![CI](https://github.com/eunsolch/semiconductor-fab-scheduling/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/eunsolch/semiconductor-fab-scheduling/actions/workflows/ci.yml?query=branch%3Amain)

A wafer lot visits the same machines again and again, layer by layer. Whenever a machine is free, somebody has to decide which of the waiting lots comes next. For a long time, most wafer fabs have used dispatching rules for that [[2](#references), [3](#references)]. **Can mathematical optimization and rescheduling after every breakdown do better, by how much, and when can they not?** This project answers the question in a simulated fab, with dispatching rules that were tuned first, and with a solver (Google OR-Tools CP-SAT) that runs on a laptop.

This is an independent portfolio project for learning and engineering. **All factories in it are simulated.** It uses no data of a real fab, was never used in one, and is not a product. The numbers say something about these models, and nothing about Samsung Electronics, SK hynix or any other company.

![Change of the weighted tardiness with dynamic rescheduling, for two factories and six scenarios](docs/results/comparison.png)

*Weighted tardiness: how many minutes the lots are late, times their weight. Look-ahead uses no solver, so the orange marks show what the solver adds.*

## Results at a glance

**Yes, for due dates.** With 50 lots, dynamic rescheduling had 25% to 56% less weighted tardiness than the rule that was best in the pilot, in all 12 combinations of factory and scenario. (In one of them, another of the five tuned rules turned out to be better. Against that one, the gain is 19%.) In six combinations nothing unexpected happens, and there the method cannot lose by construction, so only the size of the gain counts. The real test is the other six, with breakdowns or urgent lots: 25% to 40% less.

**The weak point is old plans with wrong processing times.** When the real times were up to 25% off, no gain was certain any more, and in one case the simple rule was far better. That was with a new plan only every eight hours. With hourly plans the large loss disappeared in a [follow-up on new problems](docs/results/README.md#more-frequent-plans), but ten problems show neither a certain gain nor that no loss is left.

- **Not all of it comes from the solver.** Simulating the rules into the future, without any optimization, already reaches 26% to 88% of the gain. Compared with that, the solver lowers weighted tardiness by another 8% to 37% in 10 of 12 combinations. In the other two, its effect is not certain.
- **Planning once is worse than not planning.** After breakdowns or urgent lots, a plan that is never renewed was 3% to 33% worse than the rule if it was used only as priorities. If the machines also kept its exact order, weighted tardiness was 4 to 7 times as high.
- **More lots on time, but no more capacity.** The share of lots on time rose by 3 to 18 percentage points. The mean cycle time fell by only 1% to 7%, and the makespan hardly changed (2% shorter to 4% longer). Throughput and machine use, evaluated with 100 lots in two scenarios, stayed almost the same.
- **Larger problems with surprises are harder.** With 100 lots the gain stayed where nothing unexpected happened (68% and 38%). With breakdowns and urgent lots together it was 19% in the synthetic fab, and 13% in the Mini-Fab, where it is not certain (ten problems each).
- **Better plans, mostly without proof.** Only 15% to 32% of the plans were proven to be the best for their window. The median gap to the proven bound was 67% to 100%, so the distance of the others to the optimum is unknown.
- **Everything is counted:** 4,900 final simulations and 300 of the follow-up, none failed, and an independent validator found no violated constraint. The [protocol of the experiments](docs/protocol.md) was fixed before the first one.

The tables are generated from the [published results](docs/results/README.md), and [tests](tests/test_results.py) recalculate them and the main numbers in this text.

## The problem

- **Reentrant routes.** Each layer of a chip needs lithography, etching and other steps, so lots in early and late stages compete for the same machines. A decision for one lot delays others that are ten steps ahead or behind.
- **Batches.** Furnaces process up to three lots for hours. Start now with two, or wait for the third?
- **Setups.** Changing the reticle takes time. Avoid the change, or serve the late lot first?
- **Surprises.** Machines break down for hours, and urgent lots arrive.

Two factories are simulated. One is an **adaptation of Intel's Mini-Fab** (five machines, six steps, 1994), whose numbers are public. The other is an **invented fab** with 14 machines in six groups and up to 15 steps. [The model](docs/model.md) lists every rule, and what was simplified or left out. [Sources](docs/sources.md) explains why the larger testbed SMT2020 is not used.

## How it works

```mermaid
flowchart LR
    scenario["Problem from a seed<br/>lots, due dates, maintenance,<br/>breakdowns, urgent lots"] --> simulator["Simulator<br/>knows everything"]
    simulator -- "only what is known now" --> method{"Method"}
    method -- "start these lots" --> simulator
    method --- rules["Dispatching rules<br/>FIFO, SPT, EDD, CR, ATC"]
    method --- planner["Planner<br/>simulates all rules,<br/>the solver improves<br/>the best plan"]
    simulator -- "schedule" --> validator["Validator<br/>shares no code,<br/>then the measures"]
```

| Method | What it does |
|---|---|
| **FIFO, SPT, EDD, CR** | First in first out; shortest processing time; earliest due date; critical ratio |
| **ATC** | Apparent tardiness cost: weight, processing time and time to spare in one formula. A stronger rule, so that the comparison is not too easy |
| **look-ahead** | Simulates all five rules, and the plan so far, into the future at every planning. The best simulated schedule becomes the plan, and every machine keeps its order until the next planning. **No solver.** It shows how much of a gain comes from looking ahead alone |
| **dynamic** | The same, and then the solver improves the next two days of that plan. A new plan after every breakdown, repair and urgent lot, and at least every eight hours |
| **plan-order, plan-priority** | The plan that dynamic would follow without surprises, made at the beginning and never changed. Machines keep its order, or use it only as priorities |
| **full-knowledge** | Knows all breakdowns and urgent lots beforehand. A reference, not a method that anybody could use |

All rules put urgent lots first. Whether and how long they avoid setups and wait for fuller batches was [tuned](docs/results/README.md#settings-of-the-rules) for each rule, factory and scenario in a pilot with other problems. The formulas are on the page of the [model](docs/model.md#the-dispatching-rules). Except for full-knowledge, no method can see the future: tests change it and check that no earlier decision changes.

## The optimization

For each operation *i* of lot *j*: a start *s*, an end *e*, and one Boolean *x* for each eligible machine.

| | |
|---|---|
| **Goal 1** | Smallest sum of weight x tardiness, with tardiness ≥ end of the last planned step + expected time for the steps behind the window - due date, and ≥ 0 |
| **Goal 2** | Without making goal 1 worse: smallest sum of completion times. Goal 1 always decides first. Where one search handles both, goal 1 has a factor larger than any possible change of goal 2, so there is no weight to choose |
| **Route** | *s* of a step ≥ *e* of the step before; *s* of the first planned step ≥ the minute at which the lot is free: its release, or the end of the step that is running |
| **One machine** | Exactly one *x* of each operation is true |
| **One run at a time** | The intervals [*s*, *e*) of a machine do not overlap each other or planned maintenance |
| **Setups** | The runs of a machine form a circuit. The arc from one run to the next decides the setup, which belongs to the interval |
| **Batches** | Each operation leads a batch or joins a leader of its family. Joining means the same start and machine. At most two join a leader |

The problem contains the operations that the best simulated plan starts in the next two days, at most 240. The same simulation gives the expected time behind the window, and there the plan keeps its order.

**What "the solver" means here.** With one worker, CP-SAT found better plans only for small problems: from 100 operations on, it improved none of 18 [planning problems](docs/results/README.md#solver-times). Eight workers did better on medium ones, but their answers cannot be repeated exactly. So this project adds its own [search in neighbourhoods](src/fab_scheduling/cpsat.py): again and again it releases a small part of the plan, keeps the order of everything else, and lets CP-SAT find the best place. With the same work, that improved all 18, by 2% to 27% on average, less for larger ones. In the experiments, 20% of the work goes to the complete problem and 80% to this search. The limit is work and not time, so a slower or busy computer finds the same plan.

**Why the answers can be trusted:**

- Tiny random problems with batches, setups and maintenance have the same optimum as a [complete enumeration](tests/enumeration.py), and [public test problems](tests/test_cpsat.py) have the published one.
- Model and simulator agree: a schedule of a rule has the same value in both.
- Every schedule goes through a [validator](src/fab_scheduling/validator.py) that shares no code with the simulator or the solver.
- A new plan is simulated first. It is used only if it is better than the best rule.

## Results

Mean weighted tardiness of 20 problems with 50 lots. The best of the five rules in the pilot is the opponent. Bold: "better" as defined in the [protocol](docs/protocol.md#main-comparison), which corrects for the number of comparisons and asks for more than 5%. "Not decided": the interval contains 0, so these 20 problems cannot tell whether there is a difference.

<!-- brief -->
| Factory | Scenario | Best rule of the pilot | look-ahead | dynamic | dynamic against the rule | dynamic against look-ahead |
| --- | --- | --- | --- | --- | --- | --- |
| Mini-Fab | normal | 5,087 | 3,544 | 2,216 | **-56%** | **-37%** |
| Mini-Fab | busy | 10,554 | 7,550 | 6,017 | **-43%** | **-20%** |
| Mini-Fab | bottleneck | 16,322 | 14,660 | 9,956 | **-39%** | **-32%** |
| Mini-Fab | breakdowns | 6,742 | 4,944 | 4,041 | **-40%** | -18% (not decided) |
| Mini-Fab | urgent | 18,070 | 15,164 | 12,686 | **-30%** | **-16%** |
| Mini-Fab | combined | 23,007 | 19,905 | 15,796 | **-31%** | **-21%** |
| Synthetic | normal | 2,052 | 1,513 | 1,198 | **-42%** | **-21%** |
| Synthetic | busy | 4,258 | 3,044 | 2,809 | **-34%** | **-8%** |
| Synthetic | bottleneck | 8,740 | 5,886 | 5,357 | **-39%** | **-9%** |
| Synthetic | breakdowns | 5,444 | 4,810 | 4,015 | **-26%** | **-17%** |
| Synthetic | urgent | 7,082 | 5,262 | 4,547 | **-36%** | **-14%** |
| Synthetic | combined | 13,888 | 10,775 | 10,365 | **-25%** | -4% (not decided) |
<!-- end -->

In normal, busy and bottleneck nothing unexpected happens. There, dynamic simulates its plans exactly and cannot lose against a rule, so only the size of the gain is a result. The other three are the real test. All intervals, methods and sizes are in the [results](docs/results/README.md). [What the results mean](docs/analysis.md) discusses bottlenecks, urgent lots, computing time and the cases where a rule is enough.

### When a simple rule is better

![Change against the best rule if the real processing times differ from the planned ones](docs/results/hidden.png)

The main comparison assumes that the planned processing times are right. Here they are off, and no method knows it. A rule decides in every moment with what is really there. A plan fixes the order for up to eight hours, and small delays add up. In the synthetic fab without disruptions, with times off by up to 25%, dynamic had **92% more** weighted tardiness than the rule. look-ahead lost in the same way, so the solver is not the reason.

**Fresh plans take away the large loss.** That was the result of a follow-up on ten new problems for each case. It was added after the results were known, and written down before its runs. With a plan every eight hours the loss came back (+89%). With a plan every hour it was gone (-2%, 95% interval -32% to +28%), but a smaller loss cannot be excluded with ten problems. In the other three cases, look-ahead with hourly plans was 17% to 21% better than the rule. The solver added nothing visible in the case where both were tested, and hourly plans took seven times as long to calculate. More in the [results](docs/results/README.md#more-frequent-plans).

### One breakdown

![The plan before and after a breakdown](docs/results/rescheduling.png)

Machine D stops. In the new plan, machine C starts 14 runs instead of 9 in the first 24 hours, and the batches of the furnaces A and B are put together in a new way. Such a plan took 3.5 to 6.3 seconds (medians) on an Apple M2, and at most 22.

## Try it

Python 3.11 or later, on Linux or on a Mac with Apple Silicon.

```bash
git clone https://github.com/eunsolch/semiconductor-fab-scheduling.git
cd semiconductor-fab-scheduling
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
fab-scheduling demo
```

The demo compares all methods on one small problem, without internet and in less than a minute. More:

```bash
fab-scheduling compare --factory synthetic --kind breakdowns --lots 20 --seed 3
fab-scheduling simulate --kind urgent --method dynamic --out schedule.json
fab-scheduling check schedule.json      # the validator alone
```

In Python:

```python
from fab_scheduling.rules import RulePolicy
from fab_scheduling.scenarios import Case, make
from fab_scheduling.simulator import simulate
from fab_scheduling.validator import check, recompute

scenario = make(Case("mini-fab", "combined", lots=20, seed=1))
for rule in ("FIFO", "SPT", "EDD", "CR", "ATC"):
    schedule = simulate(scenario, RulePolicy(rule))
    print(rule, len(check(scenario, schedule)), "violations, weighted tardiness", recompute(scenario, schedule)["weighted_tardiness"])

# FIFO 0 violations, weighted tardiness 5777
# SPT 0 violations, weighted tardiness 7814
# EDD 0 violations, weighted tardiness 5129
# CR 0 violations, weighted tardiness 3932
# ATC 0 violations, weighted tardiness 5117
```

## Reproduce

The schedules of the solver are part of the repository, and those of the rules follow exactly from the seed. So the results can be checked without calculating a new plan:

```bash
pip install -c constraints.txt -e ".[report,test]"
python -m pytest
python -m benchmarks.collect --check --out docs/results
python -m benchmarks.collect --check --out docs/results/follow-up
python -m benchmarks.report --check
```

With Python 3.11, leave out `-c constraints.txt`. The tests take some minutes. On a Mac with little free memory, the test of the memory limit can fail ([why](docs/results/README.md#measured-memory)). The two `collect` commands send all 1,160 schedules of the solver and those of the follow-up through the validator, and simulate all runs of the five rules again. The last one compares the tables with the published runs.

Look-ahead is left out there, because its 640 runs take some minutes more. With `--look-ahead` they are simulated again, too. The columns about plans come from [plans.csv.gz](docs/results/plans.csv.gz), and the tests compare them.

All runs from the beginning took about 10 hours on a MacBook with an Apple M2 and 8 GB, with one to four at a time. After an interruption, the same command continues. The last one measures times, so it needs a quiet computer:

```bash
python -m benchmarks.matrix final --out artifacts/final.jsonl
python -m benchmarks.matrix sensitivity --out artifacts/sensitivity.jsonl
python -m benchmarks.matrix follow-up --out artifacts/follow-up.jsonl
python -m benchmarks.timing --out artifacts/timing.json    # half an hour
```

These commands replace the published files with the new runs, and draw the tables and figures again:

```bash
python -m benchmarks.collect --out docs/results \
    artifacts/final.jsonl artifacts/sensitivity.jsonl
python -m benchmarks.collect artifacts/follow-up.jsonl --out docs/results/follow-up
cp artifacts/timing.json docs/results/
python -m benchmarks.example --out docs/results
python -m benchmarks.report
```

The numbers in the text and some tests belong to the published runs and do not change with them.

The schedules of the rules and of look-ahead are the same on every computer, and the tests compare a sample of them. On the same computer, the solver repeats its plans exactly: 220 runs were calculated twice, with the same schedules. Another version of OR-Tools or another processor can lead it to other plans, so single numbers of dynamic can differ.

## Structure

| Folder | Content |
|---|---|
| [src/fab_scheduling](src/fab_scheduling) | Model, two factories, scenarios, simulator, rules, CP-SAT, rescheduling, validator, measures, experiments, command line |
| [benchmarks](benchmarks) | Pilot, matrix of experiments, solver times, statistics, tables and figures |
| [tests](tests) | Hand-calculated cases, random problems, enumeration, public test problems, published numbers |
| [docs](docs) | [Model](docs/model.md), [sources](docs/sources.md), [protocol](docs/protocol.md), [results](docs/results/README.md), [analysis](docs/analysis.md) |

[CI](.github/workflows/ci.yml) runs the tests on Linux and on Apple Silicon. One more job follows the [installation](#try-it) with the newest versions of all packages. CI runs only on pushes and pull requests, and never runs the experiments.

## Limits

- **Simulated and small.** Five and 14 machines, and up to 100 lots. A real fab has hundreds of machines and hundreds of steps for each lot. Whether the gain stays there was not tested.
- **Simplified.** No transport, operators, limited buffers, waiting time limits between steps, rework or yield. The due dates, the weights and the synthetic fab are invented.
- **Exact processing times** in the main comparison. How much depends on that is shown [above](#when-a-simple-rule-is-better).
- **Plans every eight hours** and after surprises, chosen in the pilot with exact times. A factory with uncertain times would need them more often.
- **One goal.** Everything is optimized for weighted tardiness. Changing a plan costs nothing here, although a new plan moves on average 3% to 31% of the operations that are still waiting to another machine, depending on the scenario, and single plans up to 67%.
- **Five rules.** They were tuned, but dispatching systems in real factories combine more information. Against such a system the gain would probably be smaller.
- **Few problems for the side questions.** 20 for the main comparison, but only 5 or 10 for 100 lots, the reference and the sensitivity. These results are descriptive.
- **No proven optimum** for whole schedules, and for most plans not even for their window.
- **Memory is measured roughly.** `peak_mb` in the results counts only resident memory. macOS compresses memory when it gets scarce, and the compressed part is missing, so the real need can be higher. One test of the memory limit failed once, probably for this reason, while four groups of tests ran at the same time ([details](docs/results/README.md#measured-memory)). No schedule and no comparison depends on this value.

## References

1. K. Tsakalis et al., [Modeling and Control of Reentrant Flows](https://tsakalis.faculty.asu.edu/present/intel1.pdf), Arizona State University. The numbers of the Mini-Fab, after K. Kempf, Intel, 1994.
2. O. Rose, [Some Issues of the Critical Ratio Dispatch Rule in Semiconductor Manufacturing](https://www.informs-sim.org/wsc02papers/190.pdf), 2002.
3. L. Mönch, J. Zimmermann, [Improving the Performance of Dispatching Rules in Semiconductor Manufacturing by Iterative Simulation](https://www.informs-sim.org/wsc04papers/250.pdf), 2004. The form of ATC.
4. G. Vieira, J. Herrmann, E. Lin, [Rescheduling Manufacturing Systems](https://isr.umd.edu/Labs/CIM/projects/jos-rescheduling.pdf), 2003.
5. [Google OR-Tools](https://developers.google.com/optimization/scheduling/job_shop), CP-SAT.

## License

MIT ([LICENSE](LICENSE)). The sources of numbers and test problems: [THIRD_PARTY.md](THIRD_PARTY.md). This project was built with AI assistance.
