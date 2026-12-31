"""Research control only: block new FWD-T buy submissions, preserve other rules.

python analysis/dayt_v0628_qmt_1m_20261125/no_fwd_control.py
Never edits or launches the live strategy; never connects to QMT.
"""
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backtest import replay_v0628_qmt as replay

OUT = Path(__file__).resolve().parent
original_spec = importlib.util.spec_from_file_location


def controlled_spec(name, location, *args, **kwargs):
    spec = original_spec(name, location, *args, **kwargs)
    if Path(location).resolve() == replay.STRATEGY.resolve():
        original_exec = spec.loader.exec_module
        def execute(module):
            original_exec(module)
            original_submit = module.StrategyRunner._submit_order
            def submit(runner, shares, price, label, style='COMPETE'):
                if label == 'FWD-T buy':
                    return 'SKIP', 0
                return original_submit(runner, shares, price, label, style)
            module.StrategyRunner._submit_order = submit
        spec.loader.exec_module = execute
    return spec


if __name__ == '__main__':
    with patch.object(replay.importlib.util, 'spec_from_file_location', controlled_spec):
        with patch.object(sys, 'argv', ['replay_v0628_qmt', '--data', str(OUT), '--output', str(OUT / 'no_fwd_control')]):
            replay.main()
    result = json.loads((OUT / 'no_fwd_control/result.json').read_text(encoding='utf-8'))
    result['research_intervention'] = 'block FWD-T buy at submission; arming, seed, REV-T and original daily reset retained'
    (OUT / 'no_fwd_control/result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
