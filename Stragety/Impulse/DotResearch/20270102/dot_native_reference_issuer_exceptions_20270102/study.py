from pathlib import Path
import pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_reference_issuer_exceptions_20270102';O.mkdir(exist_ok=True);P=R/'dot_native_actual_reference_repair_20270102'
Q=pd.read_csv(P/'partial_by_date.csv');D=pd.read_csv(P/'partial_differences.csv',dtype={'code':str});Q.to_csv(O/'partial_by_date.csv',index=False);D.to_csv(O/'partial_differences.csv',index=False)
# Confirm no earlier purchase of either omitted issuer event, hence no historical entitlement in the three original accounts.
cases=[('600030','2022-01-18','2022-01-27'),('601601','2021-06-29','2021-06-30')];rows=[]
for code,reg,d in cases:
    for cap in [20000,30000,50000]:
        F=pd.read_csv(R/'dot_pulse_capital_replay_20270102'/str(cap)/'fills.csv',dtype={'code':str});N=pd.read_csv(R/'dot_pulse_capital_replay_20270102'/str(cap)/'minutes.csv')
        before=F[(F.code==code)&(F.date<=reg)];assert len(before)==0
        x=D[(D.code==code)&(D.day==d)].iloc[0]
        rows.append(dict(code=code,record_day=reg,ex_day=d,capital=cap,prior_fills=len(before),native_reference=x.native,actual_reference=x.source,reference_difference=x.delta,position_at_record=0,source_hash=hashlib.sha256((P/'partial_differences.csv').read_bytes()).hexdigest()))
pd.DataFrame(rows).to_csv(O/'holding_check.csv',index=False)
assert abs((25.7+14.43*.15)/1.15-24.23)<.005
assert abs((28.87-.1)-28.77)<.005
proof=[dict(code='600030',event='rights offering 1.5 per 10 at 14.43, record 2022-01-18, ex 2022-01-27, new shares listed 2022-02-15',source=['https://www.95579.com/ueditor/jsp/upload/file/20220117/1642385015764071251.pdf','https://www.sse.com.cn/disclosure/listedinfo/announcement/c/new/2023-03-31/600030_20230331_ZC8J.pdf'],reference_formula='(25.7+1.5/10*14.43)/(1+1.5/10)=24.23043, source 24.23'),dict(code='601601',event='2020 annual cash dividend 1.20 plus 30th anniversary 0.10, Jun 2021 actual implemented',source=['https://www.cpic.com.cn/upload/resources/file/2021/03/28/55683.pdf','https://www.cpic.com.cn/upload/resources/file/2021/09/27/60892.pdf'],reference_formula='original 28.87 minus omitted 0.10 = 28.77; actual paid gross 1.30, original gross 1.20'),dict(code='000651',event='2020 annual distribution 3 per share excluding repurchase; exchange virtual distribution 16,752,531,495/6,015,730,878=2.78479; source reference ~43.32 instead of native 43.10',source=['https://static.cninfo.com.cn/finalpage/2021-08-14/1210747699.PDF','https://disc.static.szse.cn/disc/disk03/finalpage/2022-07-29/f1bcbfd5-1827-4754-813a-4daab09c217f.PDF']),dict(code='000333',event='2020 actual distribution 1.6005847 per share excluding repurchased shares, exchange virtual price base per all shares 1.57',source=['https://static.cninfo.com.cn/finalpage/2024-12-13/1222018328.PDF','https://epaper.cs.com.cn/zgzqb/html/2021-05/27/nw.D110000zgzqb_20210527_2-B012.htm'])]
(O/'issuer_proof.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf8')
(O/'result.json').write_text(json.dumps(dict(days=len(Q),matches=int(Q.matched.sum()),status_conflicts=int(Q.status_conflict.sum()),close_conflicts=int(Q.close_conflict.sum()),native_reference_differences=len(D),over_1cent=int(Q.adjusted_gt1cent.sum()),issuer_confirmed_cases=len(proof),account_holding_checks=len(rows)),indent=2));print((O/'result.json').read_text(),flush=True)

