"""Second-round Python catalog and reproducibility preflight, offline.
Usage: python catalog.py --list; python catalog.py --check; python catalog.py
--study 368 --research-root PATH/output/impulse [--run].
No broker, no external network unless user manually invokes source download scripts.
"""
from pathlib import Path
import argparse,hashlib,json,ast,subprocess,sys
CAT={
357:("dot_v2_regime_etf_strategy_20270102","strategy.py","etf","rejected"),
358:("dot_v2_fractional_regime_strategy_20270102","strategy.py","etf","rejected"),
359:("dot_v2_standardized_shock_repair_20270102","strategy.py","etf","exploratory; older contradiction 363"),
360:("dot_v2_range_reversion_strategy_20270102","strategy.py","etf","rejected"),
361:("dot_v2_shock_cross_instrument_20270102","strategy.py","etf","exploratory; older contradiction 363"),
362:("dot_v2_compression_breakout_strategy_20270102","strategy.py","etf","rejected"),
363:("dot_v2_older_independent_source_20270102","daily_proxy.py","older","proxy contradiction, no actual minute"),
364:("dot_v2_market_breadth_thrust_strategy_20270102","strategy.py","etf","rejected"),
365:("dot_v2_rebound_price_path_attribution_20270102","study.py","diagnostic","attribution only"),
366:("dot_v2_intraday_gap_repair_strategy_20270102","strategy.py","etf","rejected"),
367:("dot_v2_pit_impulse_selection_kernel_20270102","strategy.py","selection","exact selection reproduction only"),
368:("dot_v2_pit_impulse_execution_kernel_20270102","strategy.py","root","exact execution reproduction only"),
369:("dot_v2_dynamic_stock_risk_weights_20270102","strategy.py","root","rejected"),
370:("dot_v2_cross_asset_flight_state_strategy_20270102","strategy.py","root","exploratory, not accepted"),
371:("dot_v2_cross_asset_older_independent_20270102","strategy.py","root","older daily proxy only"),
372:("dot_v2_cross_asset_pulse_transfer_20270102","strategy.py","root","rejected transfer"),
373:("dot_v2_pit_quiet_pullback_stock_20270102","strategy.py","root","daily proxy rejected"),
374:("dot_v2_liquidity_capitulation_strategy_20270102","strategy.py","root","small sample, not accepted"),
375:("dot_v2_pit_dispersion_rotation_20270102","strategy.py","root","daily proxy rejected"),
376:("dot_v2_relative_basis_rotation_20270102","strategy.py","root","rejected"),
377:("dot_v2_ringfenced_flight_sleeve_20270102","strategy.py","root","exploratory architecture only"),
}
def check(parent):
    rows=[]
    for n,(folder,entry,kind,status) in CAT.items():
        p=parent/folder;assert p.is_dir() and (p/entry).is_file() and (p/"report.md").is_file()
        for f in sorted(p.glob("*.py")):
            source=f.read_text(encoding="utf-8-sig")
            tree=ast.parse(source,filename=str(f));compile(tree,str(f),"exec")
            # Static check of imports, not a formal security proof.
            imp=[]
            for x in ast.walk(tree):
                if isinstance(x,ast.Import):imp.extend(z.name for z in x.names)
                if isinstance(x,ast.ImportFrom):imp.append(x.module or "")
            suspicious=[x for x in imp if x.lower().split(".")[0] in {"xtquant","easytrader","qmt","ibapi","ib_insync","ccxt"}]
            assert not suspicious,(f,suspicious)
            rows.append(dict(study=n,folder=folder,file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),static_syntax=True,broker_imports=suspicious,disposition=status))
    return rows
def cmd_for(n,parent,root):
    folder,entry,kind,status=CAT[n];p=parent/folder/entry;out=root/folder
    if n==357:args=["--self-test","--research-root",str(root),"--out",str(out)]
    elif n==363:args=["--root",str(root),"--source",str(out),"--out",str(out)]
    elif n==367:args=["--self-test","--root",str(root),"--out",str(out)]
    else:args=["--root",str(root),"--out",str(out)]
    # These studies infer earlier strategy/output files adjacent to out; use
    # existing local research dataset. Never initiate public-source downloads.
    return [sys.executable,str(p)]+args
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--list",action="store_true");parser.add_argument("--check",action="store_true");parser.add_argument("--study",type=int,choices=sorted(CAT));parser.add_argument("--research-root",type=Path);parser.add_argument("--run",action="store_true");parser.add_argument("--report",type=Path)
    a=parser.parse_args();parent=Path(__file__).resolve().parent.parent
    if a.list:
        for n,(folder,entry,kind,status) in CAT.items():print(n,folder+"/"+entry,"|",status)
    if a.check or a.report:
        rows=check(parent);print("Static syntax validated",len(rows),"Python files across",len(CAT),"studies; no known brokerage-library import")
        if a.report:a.report.write_text(json.dumps(rows,indent=2))
    if a.study is not None:
        if a.research_root is None:parser.error("--research-root required")
        cmd=cmd_for(a.study,parent,a.research_root.resolve())
        print(subprocess.list2cmdline(cmd),flush=True)
        if a.run:
            if not a.research_root.is_dir():raise FileNotFoundError(a.research_root)
            subprocess.run(cmd,check=True)
    elif a.run:parser.error("--run requires --study")
if __name__=="__main__":main()

