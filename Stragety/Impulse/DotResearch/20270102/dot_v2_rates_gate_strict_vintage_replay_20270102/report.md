# Study 465: Strict dated-vintage replay of frozen Treasury cash gate
Pre-outcome freeze 3eef962; numeric CSV dtype-only comparator repair 8caf00a. No strategy, timing, universe, fees or sizing changed. Study 464 corrected only two pure bear-flatten mask rows: June 11 and June 12 2024; these affect offsets 13 and 14. All 160 actual 5-minute accounts rerun (4 ETFs x20 phases x2 capital), 260,240 days, 5,190 fills, max accounting error 1.46e-11. 234,280 unaffected account-days (144 accounts) match original exact numerical ledger to 1e-10; 16 affected accounts rerun. All 4 strict source repair counts unchanged. 
5w pressure median cumulative net, 2020–26 (not annualized), strict versus original versus passive:
* 159915 +80.337% vs +78.2005% vs +15.2647%; positive relative phases 18/20, CI positive 0, trim-three positive 8, median DD -41.06%.
* 510050 +35.3274% unchanged vs +16.8734%; 13/20, CI4, trim8.
* 510300 +48.7172% unchanged vs +19.4488%; 13/20, CI2, trim9.
* 510500 +59.3624% vs +58.9714% vs +37.1585%; 13/20 (previous 14), CI0, trim1.
Phase 13 growth worsened 35.34% to 26.18%, phase 14 improved 57.28% to 67.26%, demonstrating phase instability. Correcting all date-vintage values does not materially change broad conclusion: promising historical risk-off mechanism, no accepted robust alpha. Earlier equal-exposure retrospective controls were on original state and are not independently corrected here. Intraday ALFRED publication timing still not verified.
Source and executable strategy archived; full local daily/order ledgers retained off Git. No live order or brokerage.