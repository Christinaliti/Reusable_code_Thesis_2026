"""
This script tests the shock detection rule and the drop-risk
model using the synthetic datasets in the example_data folder.

To run the example:

python3 example_data/make_example_data.py
python3 example.py
"""

from pathlib import Path

import pandas as pd

from drop_risk import drop_risk
from shock_rule import shock_rule


# Find the folder where this script is located
current_folder = Path(__file__).resolve().parent

# Find the synthetic datasets
data_folder = current_folder / 'example_data'
files = sorted(data_folder.glob('*_SYNTHETIC.csv'))

# Go through each synthetic dataset
for file in files:

    # Load the dataset
    df = pd.read_csv(
        file,
        sep=';',
        parse_dates=['measurement_date']
    )

    # Sort the measurements from oldest to newest
    df = df.sort_values('measurement_date')
    df = df.reset_index(drop=True)

    scores = df['score_maintainability']

    # Detect maintainability shocks
    df['shock'] = shock_rule(scores)

    # Calculate the monthly changes in maintainability
    df['change'] = scores.diff()

    # Keep only the months where a shock was detected
    shocks = df[df['shock']]

    # Count the positive and negative shocks
    negative_shocks = (shocks['change'] < 0).sum()
    positive_shocks = (shocks['change'] > 0).sum()

    # Estimate the risk of a maintainability drop
    risk = drop_risk(scores)

    project_name = df['project'].iloc[0]
    total_months = len(df)
    total_shocks = len(shocks)

    # Print the results for the project
    print(f'\nProject: {project_name}')
    print(f'Total months: {total_months}')
    print(f'Total shocks: {total_shocks}')
    print(f'Negative shocks: {negative_shocks}')
    print(f'Positive shocks: {positive_shocks}')

    print(
        f'Risk of a drop of more than 0.05 points '
        f'in the next 3 months: {risk:.0%}'
    )

    # Print the date and size of each detected shock
    for index, row in shocks.iterrows():

        date = row['measurement_date']
        change = row['change']

        print(f'    {date:%Y-%m}  {change:+.3f}')