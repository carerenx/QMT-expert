import numpy as np
import pandas as pd
import pytest

pytest.importorskip('sklearn')

from Stragety.ArchiveRotation.online_boosting import causal_tree_scores


def fixture():
    rng = np.random.default_rng(23)
    features = rng.uniform(-.5, .5, (185, 110, 2)).astype(np.float32)
    target = features[:, :, 0] ** 2 - 1 / 12
    valid = np.ones(target.shape, dtype=bool)
    dates = pd.bdate_range('2020-01-01', periods=len(features)).strftime('%Y%m%d').astype(int).to_numpy().copy()
    return features, valid, target, dates


def test_tree_cannot_fit_labels_whose_exit_is_after_current_close():
    x, valid, target, dates = fixture()
    before, fits = causal_tree_scores(x, valid, target, dates, fit_interval=20,
                                      fit_history=80, min_train_days=40)
    changed = target.copy()
    changed[120:] += 10
    after, _ = causal_tree_scores(x, valid, changed, dates, fit_interval=20,
                                  fit_history=80, min_train_days=40)
    np.testing.assert_array_equal(before[140:160], after[140:160])
    assert not np.allclose(before[160], after[160])
    assert all(fit['last_label_sale'] <= fit['day'] for fit in fits)
    assert all(fit['parameters']['early_stopping'] is False for fit in fits)


def test_tree_learns_nonlinearity_on_unseen_dates_and_keeps_invalid_predictions_empty():
    x, valid, target, dates = fixture()
    valid[:, -1] = False
    predicted, fits = causal_tree_scores(x, valid, target, dates, fit_interval=20,
                                         fit_history=80, min_train_days=40)
    assert np.isnan(predicted[:60]).all()
    assert np.isnan(predicted[:, -1]).all()
    error = np.mean((predicted[140, :-1] - target[140, :-1]) ** 2)
    null_error = np.mean(target[140, :-1] ** 2)
    assert error < null_error * .3
    assert fits[0]['train_days'] == 40


def test_tree_rejects_pre_2020_dates():
    x, valid, target, dates = fixture()
    dates[0] = 20191231
    with pytest.raises(ValueError):
        causal_tree_scores(x, valid, target, dates)
