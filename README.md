# Maintainability Shocks

This repository contains the code developed for my bachelor thesis,
(Christina Liti, Vrije
Universiteit Amsterdam, 2026).

In my thesis, I studied the monthly maintainability scores of 35
open-source projects to understand sudden changes in maintainability
scores, which I refer to as shocks.

The purpose of this repository is to allow others to use the methods
from my thesis on their own projects.

No real measurement data is included in this repository.

## Files

| File | Description |
|---|---|
| `shock_rule.py` | Detects maintainability shocks. |
| `drop_risk.py` | Estimates the risk of a future maintainability drop. |
| `scan_check.py` | Checks for possible problems with the scans by comparing them with Git. |
| `trace_shock.py` | Compares two commits to investigate changes in the source code. |
| `example.py` | Shows how to use the shock detection and drop-risk model. |
| `example_data/` | Contains the script for generating synthetic example data. |

## Installation

Install the required Python packages:

```bash
pip install -r requirements.txt
```

Git is needed for `scan_check.py` and `trace_shock.py`.
Java and Sokrates are also needed for `trace_shock.py`.

## Example data

To generate the example datasets, run:

```bash
python3 example_data/make_example_data.py
```

Then run:

```bash
python3 example.py
```

This generates and analyses three synthetic projects.

The example data is randomly generated and is not based on real
projects or measurements from Maintainability Cloud. It is only
included to show how the code works.

## Input data

The input data should be a CSV file separated by semicolons (`;`),
with one row per monthly measurement.

The following columns are used:

| Column | Description |
|---|---|
| `measurement_date` | Date of the measurement. |
| `score_maintainability` | Overall maintainability score. |
| `score_volume` | Volume score. |
| `score_duplication` | Duplication score. |
| `score_unit_size` | Unit size score. |
| `score_unit_complexity` | Unit complexity score. |
| `score_test_ratio` | Test ratio score. |
| `score_file_size` | File size score. |
| `volume_py` | Size of the main code in person-years. |
| `repo_name` | Repository name, if the export contains multiple repositories. |

The shock detection and drop-risk model only require the monthly
maintainability scores in chronological order. The other columns
are mainly needed for checking the scans.

## 1. Shock detection

The `shock_rule.py` file contains the shock detection method used
in the thesis.

Example:

```python
import pandas as pd
from shock_rule import shock_rule

df = pd.read_csv('export.csv', sep=';')
df = df.sort_values('measurement_date')

df['shock'] = shock_rule(df['score_maintainability'])
```

The function returns `True` when a shock is detected and `False`
otherwise.

A shock is detected when a monthly change is larger than twice
the estimated usual variation of the project.

The usual variation is calculated using the Median Absolute
Deviation (MAD) of seven previous monthly changes, with a lag
of two months.

The method also uses a minimum threshold and a cooldown period
of two months for shocks in the same direction.

Since each project has different levels of variation, the
threshold is calculated separately for each project.

The first nine measurements cannot be tested because there is
not enough previous data.

## 2. Drop-risk model

The `drop_risk.py` file contains the logistic regression model
used in SQ5 of the thesis.

Example:

```python
from drop_risk import drop_risk

risk = drop_risk(df['score_maintainability'])

print(risk)
```

The function returns a probability between 0 and 1 of the
maintainability score dropping by more than 0.05 points within
the next three months.

The model uses the last seven monthly scores to calculate:

- Turbulence: the average absolute monthly change.
- Trend: the overall change during the six-month period.

Turbulence was the more useful variable in the thesis.

The model achieved an AUC of 0.66 on unseen projects. Its
performance was limited, so it should mainly be used to identify
projects that may need more attention rather than as a reliable
forecasting method.

## 3. Checking the scans

The `scan_check.py` file compares the Maintainability Cloud
measurements with the source code in Git.

Example:

```bash
python3 scan_check.py export.csv path/to/clone --branch origin/main
```

For each measurement, the script finds the latest commit before
the end of the scan date and calculates the size of the source code.

The script checks for two possible problems:

- Repeated scans: all measurement values remain the same even
  though the size of the source code has changed by more than
  0.1% and more than 1 kB.

- Volume jumps: the change in scanned volume is larger than
  expected based on the change in source code. The unexplained
  change must be greater than 2% of the previous scanned volume
  and 500 lines.

The script also checks whether a volume jump is reversed within
the following two scans.

These situations may indicate scanning problems, although they
can also be caused by actual changes in the source code.
Therefore, flagged scans should be investigated manually.

The results are saved in a CSV file.

The function can also be used directly in Python:

```python
from scan_check import check_scans

results = check_scans(df, repo, branch)
```

## 4. Comparing two commits

The `trace_shock.py` file uses Sokrates to compare the source
code between two Git commits.

Example:

```bash
python3 trace_shock.py path/to/clone abc1234^ abc1234 --duplication --jar sokrates.jar
```

Sokrates is available at:

https://github.com/zeljkoobrenovic/sokrates

The script compares:

- Lines of main code.
- Percentage of duplicated code.
- Function size.
- Function complexity.
- Changes in the longest and most complex functions.

This can help investigate which changes in the source code may
explain a maintainability shock.

For example, the following results were obtained when comparing
two commits in the Poetry repository:

```text
Duplicated code (%)                 7.71    7.08    -0.63
Lines in functions of complexity 51+ 401     174     -227

src/poetry/console/commands/show.py
def handle(): (227, 58) -> (189, 49)
```

The original Git repository is not modified during the analysis.

The `--full-tree` option can be used when some files are excluded
by Git archive through the `.gitattributes` file.

## Data and privacy

The data used in the thesis was provided through Maintainability
Cloud, a product of Claroview ApS.

The original data is not included in this repository.

This repository does not contain:

- Original maintainability measurements.
- Original subcharacteristic scores.
- Original project volume or technical debt measurements.
- Datasets derived from the original measurements.
- Private project lists or portfolio exports.
- The internal scoring model of Maintainability Cloud.
- Personal computer paths or settings.

All example datasets are synthetic.

The fitted coefficients included in `drop_risk.py` are reported
in the thesis itself.

Anyone interested in obtaining the original measurement data
should contact Claroview.

The tools can also be used with other datasets that follow
the same input format.

## Licence

A licence has not been selected yet.
Please contact the author before reusing the code.