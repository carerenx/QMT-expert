"""Rolling ridge regression using only matured execution-return labels."""

import numpy as np


def causal_scores(features, valid_prediction, targets, dates, names, *,
                  label_hold=10, fit_interval=20, fit_history=384, min_train_days=120):
    days, symbols, dimensions = features.shape
    grams = np.zeros((days, dimensions, dimensions))
    rhs = np.zeros((days, dimensions))
    useful = np.zeros(days, dtype=int)
    for day in range(days):
        mask = valid_prediction[day] & np.isfinite(targets[day])
        useful[day] = mask.sum() >= 100
        if useful[day]:
            x = features[day, mask].astype(float)
            y = targets[day, mask].astype(float)
            grams[day] = x.T @ x / len(x)
            rhs[day] = x.T @ y / len(x)
    predicted = np.full((days, symbols), np.nan, dtype=np.float32)
    coefficients = []
    w = None
    for day in range(days):
        if day % fit_interval == 0:
            # Last complete label sells on index signal + label_hold + 1.
            stop = max(0, day - label_hold)
            start = max(0, stop - fit_history)
            count = useful[start:stop].sum()
            if count >= min_train_days:
                penalty = np.eye(dimensions) * count * .02
                w = np.linalg.solve(grams[start:stop].sum(axis=0) + penalty,
                                    rhs[start:stop].sum(axis=0))
                coefficients.append(dict(day=int(dates[day]), last_label_sale=int(dates[stop + label_hold]),
                                         train_days=int(count), weights=dict(zip(names, w.tolist()))))
        if w is not None:
            mask = valid_prediction[day]
            predicted[day, mask] = features[day, mask] @ w
    return predicted, coefficients
