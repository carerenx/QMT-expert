import json
import sys

import pandas as pd
import pytest

from Stragety.ArchiveRotation import audit_distribution_account, audit_held_minute_coverage


@pytest.fixture
def account(tmp_path, monkeypatch):
    result = dict(rule='cash_only', split='validation', strict_limits=False,
                  return_basis='fees_paid_gross_distributions_tax_unsettled',
                  missing_writeoffs=[], distributions=[])
    (tmp_path / 'validation.json').write_text(json.dumps([result]), encoding='utf-8')
    (tmp_path / 'events.json').write_text(json.dumps(dict(candidates=[])), encoding='utf-8')
    nav = pd.DataFrame(dict(day=[20230103, 20230104], equity=[100_000., 100_000.], cash=[100_000., 100_000.]))
    nav.to_csv(tmp_path / 'validation_cash_only_standard_equity.csv', index=False)
    pd.DataFrame(columns=['day', 'code', 'signed_shares', 'price', 'fee']).to_csv(
        tmp_path / 'validation_cash_only_standard_orders.csv', index=False)

    def unexpected_quotes(*args, **kwargs):
        pytest.fail('a never-invested account must not query empty symbol filters')

    monkeypatch.setattr(pd, 'read_parquet', unexpected_quotes)
    return tmp_path


@pytest.mark.parametrize('incorrect_equity', [False, True])
def test_cash_only_flow_audit_still_reconciles_every_day(account, monkeypatch, incorrect_equity):
    if incorrect_equity:
        path = account / 'validation_cash_only_standard_equity.csv'
        nav = pd.read_csv(path)
        nav.loc[1, 'equity'] -= 1
        nav.to_csv(path, index=False)
    monkeypatch.setattr(sys, 'argv', ['audit', '--result-dir', str(account), '--stage', 'validation',
                                    '--events', str(account / 'events.json'), '--cache', 'unused'])
    if incorrect_equity:
        with pytest.raises(ValueError, match='cash/equity reconciliation failed'):
            audit_distribution_account.main()
    else:
        audit_distribution_account.main()
        report = json.loads((account / 'distribution_account_audit.json').read_text(encoding='utf-8'))[0]
        assert report['terminal_equity'] == 100_000
        assert report['sessions'] == 2


def test_cash_only_coverage_requires_zero_asset_stock_days(account, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['audit', '--result-dir', str(account), '--stage', 'validation',
                                    '--cache', 'unused', '--daily-reference', 'unused'])
    audit_held_minute_coverage.main()
    report = json.loads((account / 'validation_held_minute_coverage.json').read_text(encoding='utf-8'))[0]
    assert report['required_asset_stock_days'] == 0
    assert report['unresolved_stock_days'] == 0
