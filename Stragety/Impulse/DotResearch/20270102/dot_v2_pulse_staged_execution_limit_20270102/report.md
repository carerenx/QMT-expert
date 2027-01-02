# Study 404: causal staged price limits in actual historical 5m replay
## Result: reject as general replacement
- 3,420/3,420 settled, 33,148 modeled fills, 760 exact baseline checks, zero accounting errors and zero issues, 190 gate-groups. Genuine 5m source, same frozen selection, no synthetic quote.
- On fresh state-pool regular 30k stressed dip (21 dates), base +0.789%, staged buy +0.620%, both +0.565%; staged exit worsens further.
- 30k stressed jump (25 dates), base -0.397%, staged buy -0.404%, both -0.368%; both +0.029pp is small and interval crosses zero. 50k stressed jump buy -0.018pp and both -0.011pp; 50k dip modest +0.036pp for buy with interval crossing zero, 2024+ direction negative; staged both -0.025pp. Strict subsets not consistently positive.
- Dynamic limit was based on previous completed bar and higher/lower historical price bound, not ex-post VWAP price. The large theoretical price drag from Study403 does not imply this feasible passive order restriction improves returns. Keep baseline fallback and do not make order execution slower generally.
- Reproduce: python strategy.py --root <local impulse research source> --out <directory>. See protocol and paired summary for both regimes/capital/stress periods. Historical simulated fills are not guaranteed live executions. No strategy promotion.
