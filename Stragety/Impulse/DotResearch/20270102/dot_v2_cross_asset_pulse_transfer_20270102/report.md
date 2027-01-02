# Study 372: transfer flight-to-safety state to stock pulse (rejected)

Not a new minute execution engine: fixed historical account paths already simulated with genuine 5m fills are reused unchanged under a binary entry gate, otherwise cash. No continuous-account claim. Since stock pulse signals are at 10am, defensive returns MUST end at prior close (unlike closing-price ETF signal Study370). Causal shift and future mutation tested. All jumps unchanged; compare all dip entries, dip flight-only or dip not-squeeze. 61 original fixed105 (retrospective risk), 61 restored108 sensitivity (not full PIT), 40 two-pool matched dynamic-state accounts of which 29 strict fresh; 648 reset path rows across 3/5w normal/joint. No rank changes or future data, matched fractional exposure is diagnostic only.

Run python strategy.py --root PATH/output/impulse --out PATH/output/study372 (adjacent Study370). 5w joint:
- fixed105 flight dip 11 +3.46%, mixed12 +0.46%, squeeze3 +4.44%.
- restored108 sensitivity flight +3.13%, mixed +0.28%, squeeze +4.44%; flight trim best3 negative, both fixed lists' historical provenance remains uncertain.
- dynamic state pool flight 5 -2.00%, mixed9 +0.035%, squeeze1 +3.32%; fresh flight 3 -4.43%, mixed8 +0.45%. Flight-only dynamic fresh all-event mean -0.289% versus base -0.050%, exposure-matched alpha -0.403pp, block interval [-1.021,+0.055]pp. Dynamic not-squeeze also worsens.
- restored108 flight-only all-event mean +0.359% vs base +0.633%; matched +0.210pp alpha, interval [-0.442,+1.060]pp, trim3 negative. Both gates reduce original total reset return.

Three related but distinct implementations diverge, considerably limiting transferability of earlier ETF flight effect. Do not assume flight-state signal should activate/high-grade stock dip strategy, especially under point-in-time universe. Evidence is conditional on covered event subset, not proof that all stock selections fail. Keep cross-asset state as an ETF exploratory hypothesis only; not current strategy modification, no actual trading.

Next: new architecture around historically point-in-time stock quality/momentum/mean reversion across different independent signal dates, or less correlated asset class. Avoid recycling flight threshold across these same data.
