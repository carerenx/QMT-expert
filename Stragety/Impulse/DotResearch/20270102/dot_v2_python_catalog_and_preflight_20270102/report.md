# Study 378: Python reproducibility catalog and preflight

Practical handoff, no new performance claim. Consolidates Studies357–377 into one local command dispatcher; one study at a time, no broker action, default dry-print, no automatic market-data download. Each strategy remains in its original immutable research directory. Run from the research checkout:

python catalog.py --list
python catalog.py --check
python catalog.py --study 368 --research-root C:/01MyProject/QMT-expert/output/impulse
python catalog.py --study 367 --research-root C:/01MyProject/QMT-expert/output/impulse --run

Only the explicit --run invokes a study. Existing historical inputs are required, including earlier fixture manifests/results under output/impulse; these are stored locally, not invented or embedded. Output is the normal study directory in that research root; run writes study outputs there. Study363/371 data sources already saved; catalog does not download them. Optional separate diagnostic/test scripts remain documented in each study report.

Verified static syntax/AST compilation of 34 Python files across 21 studies, SHA256 per file in python_preflight.json. No known brokerage-library imports detected; this static check is not a security proof or every script's semantic validation. Actual catalog --run smoke test for Study367 passed: 61 event dates, 122 groups, 610 seats, 33,637 ranks, 765 real quote queries and 122 exact group matches. Study368 prior actual execution replay verified separately. No strategy accepted as robustly profitable solely from this preflight.

Next catalog extensions should add genuinely new strategy files and maintain explicit distinction between real source-minute simulation, proxy screening, independent stress, diagnostic and code fidelity.
