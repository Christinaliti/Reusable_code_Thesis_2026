"""
This script checks whether the Maintainability Cloud scans
are consistent with the source code in Git.

For each scan, it finds the corresponding Git commit and compares
the size of the source code with the volume reported by
Maintainability Cloud.

It checks for two possible problems:
- Repeated scans, where the scan values stay the same even
  though the code has changed.
- Volume jumps, where the scanned volume changes more than
  what can be explained by the change in the source code.

The results are saved in a CSV file.

Example:
python3 scan_check.py EXPORT.csv REPO --branch origin/main
"""

import argparse
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd


# File extensions that are considered source code
CODE = re.compile(
    r'\.(py|java|kt|scala|groovy|js|jsx|mjs|ts|tsx|vue|go|rs|'
    r'c|h|cc|cpp|cxx|hpp|hh|cs|rb|php|swift|m|mm|sql|sh|'
    r'ps1|psm1|lua|pl|pm|tcl|r)$',
    re.I
)

# Exclude tests, documentation, examples and benchmarks
NOT_CODE = re.compile(
    r'(^|/)(tests?|testing|__tests__|spec|specs|testdata|'
    r'fixtures?|docs?|documentation|examples?|samples?|'
    r'benchmarks?)(/|$)|(^|/)test_[^/]*$|_test\.[a-z]+$|'
    r'\.(spec|test)\.[jt]sx?$|Tests?\.(java|kt|scala|cs)$',
    re.I
)

# Thresholds used to detect volume jumps
JUMP = 0.02
JUMP_MIN = 500

# Maintainability Cloud values used to check for repeated scans
MC_VALUES = [
    'score_maintainability',
    'score_volume',
    'score_duplication',
    'score_unit_size',
    'score_unit_complexity',
    'score_test_ratio',
    'score_file_size',
    'volume_py'
]


def git(repo, *args):

    # Run a Git command inside the repository
    result = subprocess.run(
        ['git', *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True
    )

    return result.stdout


def code_kb(repo, commit):

    # Calculate the total size of the source code at a commit
    total_bytes = 0

    files = git(repo, 'ls-tree', '-r', '-l', commit)

    for line in files.splitlines():

        metadata, separator, path = line.partition('\t')
        parts = metadata.split()

        # Skip entries that do not have the expected information
        if len(parts) != 4:
            continue

        # Only look at Git blobs
        if parts[1] != 'blob':
            continue

        # Check if the file size is available
        if not parts[3].isdigit():
            continue

        # Skip files that are not source code
        if not CODE.search(path):
            continue

        # Exclude tests, documentation and examples
        if NOT_CODE.search(path):
            continue

        file_size = int(parts[3])

        total_bytes += file_size

    # Convert bytes to kilobytes
    return total_bytes / 1000


def check_scans(df, repo, branch='HEAD', first_parent=False):

    # Store the calculated commit sizes so that the same
    # commit does not need to be measured more than once.
    sizes = {}

    rows = []

    if first_parent:
        rule = ['--first-parent']
    else:
        rule = []

    # Go through each scan in chronological order
    for index, row in df.iterrows():

        # Include commits until the end of the scan day
        day = row.measurement_date.strftime('%Y-%m-%d')
        scan_time = day + ' 23:59:59'

        # Find the latest commit before the end of the scan day
        commit = git(
            repo,
            'rev-list',
            '-1',
            *rule,
            f'--before={scan_time}',
            branch
        )

        commit = commit.strip()

        # Calculate the code size if it is not already saved
        if commit not in sizes:
            sizes[commit] = code_kb(repo, commit)

        # Convert person-years to lines of code
        # using 7,500 lines per person-year
        scanned_lines = row.volume_py * 7500

        rows.append({
            'scan': day,
            'commit': commit[:12],
            'code_kb': sizes[commit],
            'scanned_lines': scanned_lines,
            'score': row.score_maintainability
        })

    results = pd.DataFrame(rows)

    # Calculate the number of scanned lines per kilobyte
    results['lines_per_kb'] = (
        results['scanned_lines'] / results['code_kb']
    )

    # Use the median as the usual ratio for this project
    usual_ratio = results['lines_per_kb'].median()

    # Calculate the changes between consecutive scans
    volume_change = results['scanned_lines'].diff()
    code_change = results['code_kb'].diff()

    # Estimate how much the scanned volume should have changed
    # based on the actual change in the source code
    expected_change = usual_ratio * code_change

    # Calculate the part of the volume change that is
    # not explained by the change in the source code
    results['unexplained_lines'] = (
        volume_change - expected_change
    )

    # A volume jump must exceed both 2% of the previous
    # scanned volume and 500 lines.
    previous_volume = results['scanned_lines'].shift()

    threshold = np.maximum(
        JUMP * previous_volume,
        JUMP_MIN
    )

    results['volume_jump'] = (
        results['unexplained_lines'].abs() > threshold
    ).fillna(False)

    # Check if a volume jump is reversed within the next two scans
    unexplained = results['unexplained_lines'].fillna(0).to_numpy()

    reversed_jumps = []

    for i in range(len(results)):

        reversed_jump = False

        if results['volume_jump'].iloc[i]:

            original_jump = abs(unexplained[i])

            # Look at the next two scans
            for j in range(i + 1, i + 3):

                # Make sure the scan exists
                if j >= len(results):
                    continue

                remaining_change = abs(
                    unexplained[i:j + 1].sum()
                )

                # A jump is considered reversed if less than
                # 30% of the original change remains.
                if remaining_change < 0.3 * original_jump:

                    reversed_jump = True
                    break

        reversed_jumps.append(reversed_jump)

    results['reverses'] = reversed_jumps

    # Check for repeated scans
    values = df[MC_VALUES].to_numpy(dtype=float)

    repeated_scans = [False]

    for i in range(1, len(values)):

        previous_values = values[i - 1]
        current_values = values[i]

        # Check whether all values are the same as the previous scan.
        # A small tolerance is used for floating-point numbers.
        same_values = np.isclose(
            current_values,
            previous_values,
            rtol=0,
            atol=1e-12
        ).all()

        repeated_scans.append(same_values)

    # A repeated scan is only flagged if the size of the code
    # changed by more than 0.1% and more than 1 kB.
    code_threshold = np.maximum(
        1.0,
        0.001 * results['code_kb']
    )

    code_changed = (
        results['code_kb'].diff().abs() > code_threshold
    )

    results['repeated_scan'] = (
        np.array(repeated_scans) & code_changed.to_numpy()
    )

    # Calculate the change in maintainability score
    results['score_change'] = results['score'].diff()

    return results


def main():

    # Read the arguments given by the user
    parser = argparse.ArgumentParser(
        description='Compare Maintainability Cloud scans with Git'
    )

    parser.add_argument('export')
    parser.add_argument('repo')
    parser.add_argument('--branch', default='HEAD')
    parser.add_argument('--repo-name')
    parser.add_argument('--last', type=int)
    parser.add_argument('--first-parent', action='store_true')

    args = parser.parse_args()

    # Load the Maintainability Cloud export
    df = pd.read_csv(args.export, sep=';')

    # Select a specific project if the export contains
    # more than one repository
    if args.repo_name:

        df = df[df['repo_name'] == args.repo_name]

    # Remove scans that do not have a maintainability score
    df = df.dropna(subset=['score_maintainability'])

    # Convert the measurement dates and sort the scans
    # from oldest to newest
    df['measurement_date'] = pd.to_datetime(
        df['measurement_date']
    )

    df = df.sort_values('measurement_date')
    df = df.reset_index(drop=True)

    # Optionally select only the most recent scans
    if args.last:

        df = df.tail(args.last)
        df = df.reset_index(drop=True)

    # Run the scan checks
    results = check_scans(
        df,
        args.repo,
        args.branch,
        args.first_parent
    )

    # Get the repository name for the output file
    if args.repo_name:

        name = args.repo_name

    else:

        name = Path(args.repo).resolve().name

    # Save the results next to the original export
    output_path = Path(args.export).with_name(
        f'scan_check_{name}.csv'
    )

    results.round(4).to_csv(output_path, index=False)

    # Select scans where at least one problem was detected
    flagged = results[
        results['volume_jump'] | results['repeated_scan']
    ]

    # Count the different types of problems
    total_scans = len(results)
    volume_jumps = int(results['volume_jump'].sum())
    reversed_jumps = int(results['reverses'].sum())
    repeated_scans = int(results['repeated_scan'].sum())

    # Print a short summary
    print(f'Repository: {name}')
    print(f'Total scans: {total_scans}')
    print(f'Volume jumps: {volume_jumps}')
    print(f'Reversed volume jumps: {reversed_jumps}')
    print(f'Repeated scans: {repeated_scans}')
    print(f'Results saved in: {output_path}')

    # Print the details of the flagged scans
    if len(flagged) > 0:

        columns = [
            'scan',
            'commit',
            'scanned_lines',
            'code_kb',
            'unexplained_lines',
            'score_change',
            'volume_jump',
            'reverses',
            'repeated_scan'
        ]

        print('\nFlagged scans:')
        print(
            flagged[columns].round(3).to_string(index=False)
        )


if __name__ == '__main__':
    main()