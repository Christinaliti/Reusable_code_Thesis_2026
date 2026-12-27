"""
This script contains the shock detection rule used in the thesis.

It detects unusually large changes in the monthly maintainability
scores of a project.

Example:
shocks = shock_rule(df['score_maintainability'])

The function returns True for months where a shock is detected
and False for the remaining months.
"""

import numpy as np


def shock_rule(score, k=2.0, window=7, lag=2, cooldown=2):

    # Convert the scores into a NumPy array
    scores = np.asarray(score, dtype=float)

    # Calculate the change between consecutive months
    # The first month has no previous score
    changes = np.diff(scores, prepend=np.nan)

    # Keep the absolute changes, excluding zeros and missing values
    valid_changes = []

    for change in changes:
        if not np.isnan(change) and change != 0:
            valid_changes.append(abs(change))

    # Calculate the minimum value used for the threshold
    # using the 25th percentile of the non-zero changes
    if len(valid_changes) > 0:
        floor = np.percentile(valid_changes, 25)
    else:
        floor = 0.0

    # Initially, no month is considered a shock
    shocks = np.zeros(len(changes), dtype=bool)

    # Keep track of the last positive and negative shock
    last_positive_shock = -99
    last_negative_shock = -99

    for month in range(lag + window, len(changes)):

        # Select the previous 7 monthly changes,
        # leaving a gap of 2 months
        start = month - lag - window + 1
        end = month - lag + 1

        previous_changes = changes[start:end]

        # Calculate the median of the previous changes
        median = np.median(previous_changes)

        # Calculate the Median Absolute Deviation (MAD)
        deviations = np.abs(previous_changes - median)
        mad = np.median(deviations)

        # Estimate the variability of the previous changes
        sigma = max(1.4826 * mad, floor)

        # Calculate the threshold for detecting a shock
        threshold = k * sigma

        current_change = changes[month]

        # Check if enough time has passed since the last
        # shock in the same direction
        if current_change > 0:
            last_shock = last_positive_shock
        else:
            last_shock = last_negative_shock

        # A shock must exceed the threshold and satisfy
        # the cooldown condition
        if abs(current_change) > threshold:

            if month - last_shock > cooldown:

                shocks[month] = True

                if current_change > 0:
                    last_positive_shock = month
                else:
                    last_negative_shock = month

    return shocks