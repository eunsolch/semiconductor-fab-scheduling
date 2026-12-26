# Sources, and decisions about data

All sources were read on December 25, 2026.

## Mini-Fab

**Used:** [slides](https://tsakalis.faculty.asu.edu/present/intel1.pdf) by K. Tsakalis and others, Arizona State University. They cite K. Kempf, "Detailed description of a Two-Product, Five-Machine, Six-Step Re-entrant Semiconductor Manufacturing System", Intel, August 1994. The report itself was not available. The slides name no licence. This project describes their numbers in its own words and copies neither text nor figures.

**Published versions differ,** so results of different papers cannot be compared without a look at the parameters:

| | Slides, [McGinnis](https://leonmcginnis.com/wp-content/uploads/2023/04/IntelMiniFabCaseStudy02012021.pdf), [Eindhoven thesis](https://dc.wtb.tue.nl/lefeber/do_download_pdf.php?id=74) | Papers of the Winter Simulation Conference [2005](https://www.informs-sim.org/wsc05papers/271.pdf) and [2009](https://www.informs-sim.org/wsc09papers/154.pdf) |
|---|---|---|
| Step 5 | 255 minutes | 225 minutes |
| Unloading of the furnaces | 40 minutes | 20 minutes (2005) |
| Setups of lithography | 5, 10 or 12 minutes | 10 minutes (2005) |

None of these sources gives due dates.

## SMT2020: not used

[SMT2020](https://doi.org/10.1109/TSM.2020.3001933) by Kopp, Hassoun, Kalir and Mönch is a public testbed with four models of a wafer fab, much larger than the factories here: 105 tool groups, about a thousand machines, and routes of up to 583 steps. It can be [downloaded](https://p2schedgen.fernuni-hagen.de/downloads/simulation) without registration (110 MB). It was not used, for two reasons:

- **Unclear terms.** The abstract calls it "open to public use", but neither the website nor the pages around it name a licence. Results that nobody else could check without the data would be of little value, and a published extract would need a permission that does not exist.
- **Size.** Published simulations cover two years, including one year of warm-up. A part small enough for a constraint program on a laptop would be a new problem, cut out for this project, and not an external validation.

The [public test problems](../THIRD_PARTY.md#public-test-problems) with known optimal values are the external check of the constraint program instead.

## Methods

- Dispatching rules and flow factors: O. Rose, [Some issues of the critical ratio dispatch rule](https://www.informs-sim.org/wsc02papers/190.pdf), 2002. ATC goes back to Vepsalainen and Morton (1987); the formula here follows L. Mönch and J. Zimmermann, [Improving the performance of dispatching rules in semiconductor manufacturing by iterative simulation](https://www.informs-sim.org/wsc04papers/250.pdf), 2004.
- Rescheduling: G. Vieira, J. Herrmann and E. Lin, [Rescheduling manufacturing systems: a framework of strategies, policies, and methods](https://isr.umd.edu/Labs/CIM/projects/jos-rescheduling.pdf), 2003.
- Flexible job shops with CP-SAT: Google's [job shop guide](https://developers.google.com/optimization/scheduling/job_shop) and [example](https://github.com/google/or-tools/blob/v9.15/examples/python/flexible_job_shop_sat.py).
- Large neighbourhood search: P. Shaw, Using Constraint Programming and Local Search Methods to Solve Vehicle Routing Problems, 1998.
- Little's law over a finite time: J. Little, [Little's Law as Viewed on Its 50th Anniversary](https://people.cs.umass.edu/~emery/classes/cmpsci691st/readings/OS/Littles-Law-50-Years-Later.pdf), 2011.
