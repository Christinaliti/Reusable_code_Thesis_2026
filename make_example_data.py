"""
The below script creates synthetic datasets to test the tools
without using real project data.

The values are randomly generated using manually selected
parameters. They are not based on real projects or data
from Maintainability Cloud.

The CSV files follow the structure of a monthly
Maintainability Cloud export.

"""

from pathlib import Path

import numpy as np
import pandas as pd


# Folder where the CSV files will be saved
current_folder = Path(__file__).resolve().parent

# Maintainability subcharacteristics
SUBS = [
    'score_volume',
    'score_duplication',
    'score_unit_size',
    'score_unit_complexity',
    'score_test_ratio',
    'score_file_size'
]

# Parameters for each synthetic project:
# Number of months, starting score, usual monthly change,
# probability of a jump and starting volume in person-years
PROJECTS = {
    'synthetic_calm': (48, 4.0, 0.003, 0.05, 10.0),
    'synthetic_busy': (60, 3.0, 0.010, 0.10, 40.0),
    'synthetic_mixed': (36, 2.5, 0.006, 0.08, 20.0)
}


def project(name, months, start, move, p_jump, size, rng):

    # Generate small random monthly changes
    steps = rng.normal(0, move, months)

    # Randomly select months where a sudden jump occurs
    jumps = rng.random(months) < p_jump

    number_of_jumps = jumps.sum()

    # A jump can be either positive or negative
    directions = rng.choice([-1, 1], number_of_jumps)

    # Generate the size of each jump
    jump_sizes = rng.uniform(0.05, 0.25, number_of_jumps)

    steps[jumps] += directions * jump_sizes

    # The first month starts at the initial score
    steps[0] = 0

    # Calculate the maintainability scores over time
    score = start + np.cumsum(steps)

    # Keep the scores within the Maintainability Cloud scale
    score = np.clip(score, 0.5, 5.5)

    # Generate the monthly measurement dates
    dates = pd.date_range(
        '2020-01-28',
        periods=months,
        freq='MS'
    )

    dates = dates + pd.Timedelta(days=27)

    # Create the dataframe
    df = pd.DataFrame({
        'measurement_date': dates,
        'score_maintainability': score.round(4)
    })

    # Generate scores for each maintainability subcharacteristic
    for subcharacteristic in SUBS:

        # Give each subcharacteristic a different starting offset
        offset = rng.uniform(-1.0, 1.0)

        # Generate additional random monthly changes
        changes = rng.normal(0, move, months)

        sub_scores = score + offset + np.cumsum(changes)

        # Keep the subcharacteristic scores within the same scale
        sub_scores = np.clip(sub_scores, 0.5, 5.5)

        df[subcharacteristic] = sub_scores.round(4)

    # Generate changes in the size of the project
    growth = rng.normal(0.005, 0.01, months)

    # Allow larger volume changes during months with jumps
    growth[jumps] += rng.uniform(-0.1, 0.1, number_of_jumps)

    # Calculate the project volume in person-years
    volume = size * np.exp(np.cumsum(growth))

    df['volume_py'] = volume.round(3)

    # Add the project name as the first column
    df.insert(0, 'project', name)

    return df


def main():

    # Use a fixed random seed so that the same datasets
    # are generated every time the script is executed
    rng = np.random.default_rng(2026)

    for name, parameters in PROJECTS.items():

        # Get the parameters for the current project
        months, start, move, p_jump, size = parameters

        # Generate the synthetic dataset
        df = project(
            name,
            months,
            start,
            move,
            p_jump,
            size,
            rng
        )

        # Create the output file path
        output_path = current_folder / f'{name}_SYNTHETIC.csv'

        # Save the dataset as a semicolon-separated CSV file
        df.to_csv(
            output_path,
            sep=';',
            index=False,
            date_format='%Y-%m-%d'
        )

        print(f'Created {output_path.name}')


if __name__ == '__main__':
    main()