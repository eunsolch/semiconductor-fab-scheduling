# What the results mean

Each answer separates what was **measured** in the simulations from the **interpretation**, which is a reading of the numbers and was not tested on its own. Unless noted, the numbers are means of 20 problems with 50 lots. All tables are in the [results](results/README.md). "The rule" and "the best rule" always mean the rule that was best in the pilot. Nothing here was measured in a real factory.

## Why are routes that come back to the same machines difficult?

**Measured:** in the Mini-Fab, every lot needs lithography twice, and this one machine works or changes its setup for 86% of the time (100 lots, normal). Over both factories, the worst of the five tuned rules had up to 2.6 times the weighted tardiness of the best one (synthetic, normal; up to 2.4 times in the Mini-Fab), with the same lots and the same machines. No experiment removed the repeated visits, so their own effect was not measured.

**Interpretation:** lots at the beginning and at the end of their route wait in the same queue. If late stages go first, lots leave the factory quickly, but the furnaces may run empty. If early stages go first, the queue comes back some hours later. Each rule solves one side of this. A plan can weigh both, because it sees where the lots will be next.

## How does a bottleneck create queues?

**Measured:** with planned arrivals of 80% of the capacity, breakdowns and urgent lots, about five lots wait at the lithography of the synthetic fab on average, and the queue [grows from one to about ten](results/README.md#flow) within four days (100 lots). In the Mini-Fab with only one implanter, a lot waits 340 minutes there with ATC and 281 with dynamic. With 50 lots, dynamic shortens this wait by 10% to 17% in eight of the 12 combinations, and hardly in the other four. With 100 lots, it is between 6% shorter and 4% longer. Throughput is almost the same with the rule, look-ahead and dynamic (at most 2% apart with 100 lots). Only the fixed plan loses more than a quarter of it when there are breakdowns and urgent lots.

**Interpretation:** close to full load, lost hours of a bottleneck are never caught up. Scheduling mainly decides who waits, and it can shorten the mean wait at the bottleneck a little. Lithography is the bottleneck by calculation. The furnaces of the synthetic fab are about as busy, because their batches are rarely full.

## What does dynamic rescheduling do for due dates?

**Measured:** 25% to 56% less weighted tardiness than the best rule and 3 to 18 percentage points more lots on time. In one of the 12 combinations, another rule turned out to be better, and against that one the gain is 19%. Between 26% and 88% of the gain comes from simulating the rules ahead, without a solver.

**Interpretation:** the rules know the due date of a lot, but not the queue in front of it. Even a simulation of the next few days makes this visible. The solver then finds exchanges between lots that no rule makes.

## Do optimized schedules survive disruptions?

**Measured:** only if they are made again. The fixed plan had 4 to 7 times the weighted tardiness of the rule. Used as priorities, it was 3% to 33% worse than the rule. With a new plan after every event, dynamic was better than the rule in all six combinations with surprises, and the solver had a clear part in four of them.

**Interpretation:** a plan in a fixed order lets machines wait for lots that are stuck behind a broken one. The value lies in planning again.

## What do urgent lots cost the others?

**Measured:** "urgent" adds 8% more lots. With ATC, the weighted tardiness of the ordinary lots rises from 5,087 to 14,529 in the Mini-Fab, and with dynamic from 2,216 to 10,378. Even so, only 52% of the urgent lots are on time there with dynamic.

**Interpretation:** near full load, a few more lots cost much more than their share. Better scheduling makes this smaller, but it cannot replace free capacity. Fewer urgent lots would help more than a better method.

## How does the computing time grow, and is it worth it?

**Measured:** with the work limit of the experiments (2 units of the deterministic time of CP-SAT), the time grows from less than 0.1 seconds at 10 operations to about 1.5 at 50. Up to 25 operations, the optimum is proven in at most 0.2 seconds. From 100 operations on, the limit ends the search after 2 to 6 seconds, no optimum was proven in 18 problems, and the quality falls instead: 27% better than the best rule at 100 operations, 2% to 4% at 400. In the main comparison a plan took 3.5 to 6.3 seconds (medians) and at most 22. Four times the work gave no clearly better result in five problems.

**Interpretation:** in these factories, where a step takes between 25 minutes and more than five hours, some seconds are cheap. The real price lies elsewhere: exact data, a system that follows the plan, and people who accept that a new plan moves on average 3% to 31% of the planned work to other machines. look-ahead needs no solver and about half a second to four seconds for a *whole* simulated problem. It is the first step that pays off.

## When is a simple rule the better choice?

- **Measured:** when the planned processing times are not reliable and plans are renewed only every eight hours. With real times up to 25% off, no gain against ATC was certain, and in the synthetic fab without disruptions dynamic was 92% worse. In a follow-up on new problems, added after the results were known, the large loss was gone with hourly plans (-2%, -32% to +28%). look-ahead with hourly plans was 17% to 21% better than the rule in the other three cases. All of this comes from ten problems for each case. **Interpretation:** with wrong times, plans have to be renewed often. Where that is not possible, a simple rule is the safer choice. In the synthetic fab without disruptions, it was about as good as hourly plans, with almost no computing.
- **Measured:** when plans cannot be made again after a disruption.
- **Not clear:** very tight due dates. With due dates 20% earlier, dynamic was only 6% better in the Mini-Fab, but 20% better in the synthetic fab, where even more lots were late. With five problems, that is a hint and not a result.
- **Not tested:** other goals. These plans are optimized for due dates. The makespan was between 2% shorter and 4% longer, and throughput differed by at most 2% (100 lots), so whoever cares only about these gains nothing from this planner. Whether a planner with the makespan as its goal would beat the rules is open.

## What would come next

These are ideas and were not tested: new plans exactly when the real times drift away from the plan, a plan that leaves some time free, a price for moving work to other machines, and larger factories.
