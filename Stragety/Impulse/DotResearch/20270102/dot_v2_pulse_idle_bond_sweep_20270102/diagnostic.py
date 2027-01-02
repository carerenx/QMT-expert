"""Ex-post identical entered-event calendar cash counterfactual.
Diagnostic only: not an investable strategy, since it knows skipped dates.
"""
from pathlib import Path
import argparse,importlib.util,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 s=importlib.util.spec_from_file_location("sweep",o/"strategy.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 D,D0,cl,B,Q,acts,events,actions,k,base,manifest,proof=m.prepare(r);E=pd.read_csv(o/"events.csv");S=pd.read_csv(o/"summary.csv");rows=[]
 for z in S[S.policy.str.startswith("511")].itertuples():
    dates=set(E[(E.start_capital==z.start_capital)&(E.scenario==z.scenario)&(E.policy==z.policy)].date)
    selected={dt:x for dt,x in events.items() if dt in dates};v,st,bo,ev,ch,sk=m.run(D,D0,cl,B,Q,acts,selected,actions,k,base,z.start_capital,z.scenario,"cash")
    assert set(ev.date)==dates,(z.policy,z.start_capital,z.scenario)
    cash_net=v.nav.iloc[-1]/z.start_capital-1
    rows.append(dict(capital=z.start_capital,scenario=z.scenario,policy=z.policy,events=len(dates),observed_net=z.net,cash_same_entered_dates_net=cash_net,incremental=z.net-cash_net,dates=" ".join(sorted(dates))))
 R=pd.DataFrame(rows);R.to_csv(o/"same_entered_dates_oracle.csv",index=False);print(R[(R.capital==50000)&(R.scenario=="joint")].round(5).to_string(index=False));print(R[(R.capital==200000)&(R.scenario=="joint")].round(5).to_string(index=False))
if __name__=="__main__":main()
