"""Small fixed histogram boosting model with chronological, mature-label fits."""

import numpy as np

from Stragety.ArchiveRotation.date_scope import validate_days


def causal_tree_scores(features, valid_prediction, targets, dates, *, label_hold=20,
                       fit_interval=60, fit_history=384, min_train_days=120):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from threadpoolctl import threadpool_limits

    validate_days(dates)
    days, symbols, _ = features.shape
    mask = valid_prediction & np.isfinite(targets)
    useful = mask.sum(axis=1) >= 100
    predicted = np.full((days, symbols), np.nan, dtype=np.float32)
    fits = []
    model = None
    with threadpool_limits(limits=4):
        for day in range(days):
            if day % fit_interval == 0:
                # Signal i buys on i+1 and its label sells on i+hold+1.
                # At today's close, only i <= today-hold-1 is observable.
                stop = max(0, day - label_hold)
                start = max(0, stop - fit_history)
                training_days = np.flatnonzero(useful[start:stop]) + start
                if len(training_days) >= min_train_days:
                    selected = mask[training_days]
                    x = features[training_days][selected]
                    y = targets[training_days][selected]
                    counts = selected.sum(axis=1)
                    # Give each date equal total weight, as in the ridge control.
                    weights = np.repeat(len(x) / (len(training_days) * counts), counts)
                    model = HistGradientBoostingRegressor(
                        learning_rate=.05, max_iter=80, max_leaf_nodes=15,
                        min_samples_leaf=200, l2_regularization=1., max_bins=63,
                        early_stopping=False, random_state=0)
                    model.fit(x, y, sample_weight=weights)
                    fits.append(dict(day=int(dates[day]), first_label_signal=int(dates[training_days[0]]),
                                     last_label_signal=int(dates[training_days[-1]]),
                                     last_label_sale=int(dates[training_days[-1] + label_hold + 1]),
                                     train_days=len(training_days), train_samples=len(x),
                                     internal_random_validation=False, parameters=model.get_params()))
                    print('tree fit', dates[day], 'days', len(training_days), 'samples', len(x), flush=True)
            if model is not None:
                allowed = valid_prediction[day]
                if allowed.any():
                    predicted[day, allowed] = model.predict(features[day, allowed])
    return predicted, fits
