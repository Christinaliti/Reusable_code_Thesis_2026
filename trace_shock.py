"""
This script compares two commits of  Git repository using Sokrates.

The goal is to understand what changes in the source code could
explain a maintainability shock.

It compares:
- Lines of code
- Code duplication
- Function size
- Function complexity
- Changes in the longest and most complex functions

Example:
python3 trace_shock.py REPO COMMIT_BEFORE COMMIT_AFTER --jar sokrates.jar

The original repository is not modified.
"""

import argparse
import gzip
import json
import os
import subprocess
import tempfile
from pathlib import Path


# Risk categories used by Sokrates
BANDS = ['negligible', 'low', 'medium', 'high', 'veryHigh']

# Function size categories based on lines of code
SIZE_LABELS = ['1-10', '11-20', '21-50', '51-100', '101+']

# Function complexity categories based on the McCabe index
COMPLEXITY_LABELS = ['1-5', '6-10', '11-25', '26-50', '51+']


def git(repo, *args, binary=False):
    # Run a Git command inside the repository
    result = subprocess.run(
        ['git', '-c', 'core.quotepath=off', *args],
        cwd=repo,
        capture_output=True,
        check=True
    )

    if binary:
        return result.stdout

    return result.stdout.decode('utf-8', 'replace')


def extract(repo, commit, destination, full_tree=False):
    # Copy the files of a specific commit without changing
    # the current state of the repository.

    if not full_tree:
        archive = git(repo, 'archive', commit, binary=True)

        subprocess.run(
            ['tar', '-x', '-C', str(destination)],
            input=archive,
            check=True
        )
        return

    # Git archive can exclude some files.
    # With full_tree we collect all the files instead.
    entries = []

    tree = git(repo, 'ls-tree', '-r', '-z', commit, binary=True)

    for line in tree.split(b'\0'):

        if not line:
            continue

        metadata, path = line.split(b'\t', 1)
        mode, kind, sha = metadata.split()

        # A blob represents file content in Git
        if kind == b'blob':
            entries.append((
                mode,
                sha.decode(),
                path.decode('utf-8', 'replace')
            ))

    # Read the files together instead of running a separate
    # Git command for every file, which would be slower.
    with tempfile.TemporaryFile() as file_ids:

        for mode, sha, path in entries:
            file_ids.write((sha + '\n').encode())

        file_ids.seek(0)

        result = subprocess.run(
            ['git', 'cat-file', '--batch'],
            cwd=repo,
            stdin=file_ids,
            capture_output=True,
            check=True
        )

        output = result.stdout

    position = 0

    # Read each file from the Git output
    for mode, sha, path in entries:

        header_end = output.index(b'\n', position)
        header = output[position:header_end]

        size = int(header.split()[2])

        start = header_end + 1
        end = start + size

        data = output[start:end]
        position = end + 1

        target = Path(destination) / path

        # Create the folder if it does not exist
        target.parent.mkdir(parents=True, exist_ok=True)

        if mode == b'120000':
            # This mode represents a symbolic link
            try:
                os.symlink(data.decode(), target)
            except OSError:
                pass
        else:
            target.write_bytes(data)


def measure(repo, commit, jar, duplication=False,
            full_tree=False, cache='.sokrates_cache'):

    # Get the full commit hash
    sha = git(repo, 'rev-parse', commit).strip()

    repo_name = Path(repo).resolve().name

    if duplication:
        duplication_name = 'dup'
    else:
        duplication_name = 'nodup'

    cache_name = f'{repo_name}_{sha}_{duplication_name}'

    if full_tree:
        cache_name += '_full'

    cache_file = Path(cache) / (cache_name + '.json.gz')

    # If this commit was already analysed, use the saved results.
    # This avoids running Sokrates again for the same commit.
    if cache_file.exists():
        with gzip.open(cache_file, 'rt') as file:
            return json.load(file)

    # Use a temporary folder so the original repository
    # is not affected by the analysis.
    with tempfile.TemporaryDirectory() as temp_folder:

        temp_folder = Path(temp_folder)

        source_folder = temp_folder / 'src'
        config_folder = temp_folder / 'conf'
        output_folder = temp_folder / 'out'

        source_folder.mkdir()
        config_folder.mkdir()

        extract(repo, sha, source_folder, full_tree)

        config_file = config_folder / 'config.json'

        # Initialise Sokrates
        subprocess.run(
            [
                'java', '-Xmx3g', '-jar', jar,
                'init',
                '-srcRoot', str(source_folder),
                '-confFile', str(config_file)
            ],
            capture_output=True,
            check=True
        )

        # Load the configuration created by Sokrates
        with open(config_file) as file:
            config = json.load(file)

        # Disable analyses that are not needed for this comparison
        config['analysis']['skipDuplication'] = not duplication
        config['analysis']['skipCorrelations'] = True
        config['analysis']['skipDependencies'] = True
        config['analysis']['saveSourceFiles'] = False
        config['analysis']['saveCodeFragments'] = False

        with open(config_file, 'w') as file:
            json.dump(config, file, indent=2)

        # Run the Sokrates analysis
        subprocess.run(
            [
                'java', '-Xmx3g', '-jar', jar,
                'generateReports',
                '-confFile', str(config_file),
                '-outputFolder', str(output_folder)
            ],
            capture_output=True,
            check=True
        )

        # Read the results generated by Sokrates
        results_file = output_folder / 'data' / 'analysisResults.json'

        with open(results_file) as file:
            results = json.load(file)

    # Save the results so they can be reused later
    cache_file.parent.mkdir(parents=True, exist_ok=True)

    with gzip.open(cache_file, 'wt') as file:
        json.dump(results, file)

    return results


def summary(data):
    # Collect the metrics that are relevant to the analysis

    units_data = data['unitsAnalysisResults']

    size = units_data['unitSizeRiskDistribution']
    complexity = units_data['conditionalComplexityRiskDistribution']

    duplication_data = data.get('duplicationAnalysisResults', {})
    overall_duplication = duplication_data.get('overallDuplication', {})

    duplication = overall_duplication.get('duplicationPercentage')

    results = {}

    results['lines of main code'] = (
        data['mainAspectAnalysisResults']['linesOfCode']
    )

    # Duplication is only available if it was calculated
    if duplication is not None:
        results['duplicated code (%)'] = round(duplication, 2)
    else:
        results['duplicated code (%)'] = None

    # Get the lines of code in each function size category
    for band, label in zip(BANDS, SIZE_LABELS):

        name = f'lines in functions of {label} lines'
        results[name] = size[band + 'RiskValue']

    # Do the same for function complexity
    for band, label in zip(BANDS, COMPLEXITY_LABELS):

        name = f'lines in functions of complexity {label}'
        results[name] = complexity[band + 'RiskValue']

    return results


def units(data):
    # Collect the longest and most complex functions
    # reported by Sokrates.

    functions = {}

    categories = ['longestUnits', 'mostComplexUnits']

    for category in categories:

        for function in data['unitsAnalysisResults'][category]:

            path = function['sourceFile']['relativePath']
            path = path.removeprefix('src/')

            name = function['shortName']
            lines = function['linesOfCode']
            complexity = function['mcCabeIndex']

            # Use the file path and function name to identify a function
            functions[(path, name)] = (lines, complexity)

    return functions


def changed_units(before, after, n=10):
    # Compare function size and complexity between the two commits

    before_functions = units(before)
    after_functions = units(after)

    changes = []

    all_functions = set(before_functions) | set(after_functions)

    for function in all_functions:

        old_value = before_functions.get(function)
        new_value = after_functions.get(function)

        if old_value != new_value:
            changes.append((function, old_value, new_value))

    # Sort the changed functions based on their complexity
    def get_complexity(row):

        old_value = row[1]
        new_value = row[2]

        old_complexity = 0
        new_complexity = 0

        if old_value is not None:
            old_complexity = old_value[1]

        if new_value is not None:
            new_complexity = new_value[1]

        return max(old_complexity, new_complexity)

    changes.sort(key=get_complexity, reverse=True)

    # Only return the first 10 changes by default
    return changes[:n]


def main():

    # Read the arguments given by the user
    parser = argparse.ArgumentParser(
        description='Compare two commits using Sokrates'
    )

    parser.add_argument('repo')
    parser.add_argument('before')
    parser.add_argument('after')

    parser.add_argument(
        '--jar',
        default=os.environ.get('SOKRATES_JAR')
    )

    parser.add_argument(
        '--duplication',
        action='store_true',
        help='Include duplication analysis'
    )

    parser.add_argument(
        '--full-tree',
        action='store_true',
        help='Include all files from the commit'
    )

    args = parser.parse_args()

    if not args.jar:
        parser.error('Please provide the Sokrates jar using --jar')

    # Analyse both commits separately
    before = measure(
        args.repo,
        args.before,
        args.jar,
        args.duplication,
        args.full_tree
    )

    after = measure(
        args.repo,
        args.after,
        args.jar,
        args.duplication,
        args.full_tree
    )

    before_summary = summary(before)
    after_summary = summary(after)

    # Print the column names
    print(
        f'{"Metric":44s}'
        f'{args.before[:14]:>14s}'
        f'{args.after[:14]:>14s}'
        f'{"Change":>10s}'
    )

    # Compare each metric and calculate the difference
    for metric in before_summary:

        old_value = before_summary[metric]
        new_value = after_summary[metric]

        if old_value is None or new_value is None:
            continue

        difference = new_value - old_value

        if isinstance(old_value, int):

            print(
                f'{metric:44s}'
                f'{old_value:>14,}'
                f'{new_value:>14,}'
                f'{difference:>+10,}'
            )

        else:

            print(
                f'{metric:44s}'
                f'{old_value:>14.2f}'
                f'{new_value:>14.2f}'
                f'{difference:>+10.2f}'
            )

    # Show which functions changed between the two commits
    changes = changed_units(before, after)

    if changes:

        print('\nLongest or most complex functions that changed:')
        print('(Lines of code, complexity)')

        for function, old_value, new_value in changes:

            path, name = function

            if old_value is None:
                old_value = 'not in the top 50'

            if new_value is None:
                new_value = 'not in the top 50'

            print(f'{path} {name}: {old_value} -> {new_value}')


if __name__ == '__main__':
    main()