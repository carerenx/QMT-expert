# Study 405: independent isolated mid-cap jump affordability falsification
## Pre-outcome freeze and actual replay
Nine novel dates excluded from original pulse calendar (2020–2026), 2,937 PIT-ranked candidates, both arms frozen before holding evaluation. Recovered all 42 missing quote symbols, resolved all 18 portfolios, all 18 holding matrices regular-clean and 16 strict-clean. Genuine 5m bars, official daily source and issuer action evidence. Original hold 3, exit fallback +5; 30k initial cash, 5 seats. 68/68 settled, 644 fills, zero issues or accounting errors, 18 unchanged arms exact checks, 34 matched pairs. 002653 2025-05-15 issuer proof verified, no unverified dividends.
## Outcome
| gate/scenario | dates | base | affordable | difference |
|--|--:|--:|--:|--:|
| regular normal | 9 | -1.842% | -2.078% | -0.236pp |
| regular joint | 9 | -1.906% | -2.168% | -0.262pp |
| strict normal | 8 | -2.223% | -2.488% | -0.266pp |
| strict joint | 8 | -2.296% | -2.591% | -0.294pp |
All four actually changed dates deteriorated under both cost models. Regular joint changed-only mean -0.589pp, block interval [-0.933,-0.233]pp, first-session seats +1.75, time-weighted stock exposure +21.87pp, fees +65.07 yuan. All nine joint delta interval [-0.526,-0.060]pp. Very small event count, but independent direction opposite Study397's in-sample +0.266pp; do not promote affordability as general alpha. It raises deployment of capital into unprofitable events, so seat coverage and actual risk must be interpreted jointly. Reject the rule for isolated mid-cap jump unless independent evidence for a different mechanism emerges.
Reproduce in source directory: python strategy.py --root <local impulse research source> --out <local novel source folder>. Frozen rank/selection, quote audit, coverage, source SHA and exact fill records included (raw proprietary data kept local). The prior Study402 protocol remains fixed.
