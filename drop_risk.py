"""
This script contains the drop-risk model used in SQ5 of the thesis.

The model estimates the probability of a maintainability score
dropping by more than 0.05 points within the next three months.

It uses the last seven monthly maintainability scores.

The logistic regression model was trained on 1,286 project-months
from 35 open-source projects.

The model achieved an AUC of 0.66 on unseen projects. Therefore,
it should mainly be used to identify projects that may need
more attention rather than as a reliable forecasting tool.

Around 7% of the months were followed by such a drop.

Example:
risk = drop_risk(scores)
"""

import numpy as np


# Coefficients obtained from the logistic regression model
INTERCEPT = 0.2694833875176399
TURBULENCE = 1.4187210492931663
TREND = 0.3506268439124531


def drop_risk(scores):

    # Convert the scores into a NumPy array
    scores = np.asarray(scores, dtype=float)

    # Only use the last seven monthly scores
    recent_scores = scores[-7:]

    # Check if there are enough scores
    if len(recent_scores) < 7:
        raise ValueError('At least 7 monthly scores are needed')

    # Check for missing values
    if np.isnan(recent_scores).any():
        raise ValueError('Monthly scores cannot contain missing values')

    # Calculate the changes between consecutive months
    changes = np.diff(recent_scores)

    # Turbulence measures how much the score changes on average
    absolute_changes = np.abs(changes)
    turbulence = absolute_changes.mean()

    # Calculate the overall change during the six-month period
    first_score = recent_scores[0]
    last_score = recent_scores[-1]

    trend = last_score - first_score

    # Apply the logarithmic transformation to turbulence
    # Add 0.001 to avoid taking the logarithm of zero
    log_turbulence = np.log10(turbulence + 0.001)

    # Calculate the logistic regression value
    z = (
        INTERCEPT
        + TURBULENCE * log_turbulence
        + TREND * trend
    )

    # Convert the result into a probability between 0 and 1
    probability = 1 / (1 + np.exp(-z))

    return probability