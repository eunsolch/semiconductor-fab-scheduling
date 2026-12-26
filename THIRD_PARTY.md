# Third-party notices

## Mini-Fab

The adaptation in `src/fab_scheduling/minifab.py` uses the numbers of the slides "Modeling and Control of Reentrant Flows: An Intel Sponsored Project" by K. Tsakalis, D. Rivera, A. Rodriguez, M. Kawski, J. Flores, F. Vargas and M. ElAdl, Arizona State University (https://tsakalis.faculty.asu.edu/present/intel1.pdf). They cite K. Kempf, "Detailed description of a Two-Product, Five-Machine, Six-Step Re-entrant Semiconductor Manufacturing System", Intel, Technology and Manufacturing Group, August 1994, which was not read for this project.

The slides name no licence. Only numbers and rules are used here, described in our own words and with changes ([docs/model.md](docs/model.md)). No text and no figure was copied. Neither Intel nor Arizona State University has checked or approved this project.

## Public test problems

They are used only by the tests, in `tests/data/`, without comments and additional spaces.

**`ft06.txt`:** Fisher and Thompson, from OR-Library by J. E. Beasley (https://people.brunel.ac.uk/~mastjjb/jeb/info.html). Its legal page (http://people.brunel.ac.uk/~mastjjb/jeb/orlib/legal.html) states that the MIT licence applies to all its material:

> Copyright (c) (2010) (J E Beasley)

**`mt06-edata.txt`, `mt06-rdata.txt`, `mt06-vdata.txt`** (Hurink, Jurisch and Thole), from https://github.com/SchedulingLab/fjsp-instances, MIT licence:

> Copyright (c) 2022 SchedulingLab

Both notices belong to the same licence text:

> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

The best known values are those of https://github.com/ScheduleOpt/benchmarks (read on December 25, 2026). No file of that collection is part of this repository.

## Not used: SMT2020

The testbed of Kopp, Hassoun, Kalir and Mönch (https://doi.org/10.1109/TSM.2020.3001933) can be downloaded freely, but its website names no terms of use. [docs/sources.md](docs/sources.md) explains why it is not used.

## Software

OR-Tools (Apache 2.0), Matplotlib, pytest and Hypothesis are installed as packages under their own licences. No code was copied from them.
