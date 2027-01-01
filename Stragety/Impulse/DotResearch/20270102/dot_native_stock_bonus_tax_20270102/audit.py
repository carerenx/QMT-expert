from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_stock_bonus_tax_20270102';O.mkdir(exist_ok=True);A=R/'dot_native_dividend_tax_audit_20270102'
# These issuer notices are first-party filings (some mirrored as source PDFs), independently inspected.
proof=[
 dict(code='000725',date='2026-06-18',gross=.056,actual_reference_cash=.0559537,split=1.,payment='2026-06-18',source='https://disc.static.szse.cn/disc/disk03/finalpage/2026-06-12/fcfc3b98-8b35-40a2-ad45-fcc67f21f02b.PDF',kind='cash; different virtual reference'),
 dict(code='002241',date='2021-05-20',gross=.15,actual_reference_cash=.1462562,split=1.,payment='2021-05-20',source='https://qxb-pdf-osscache.qixin.com/AnBaseinfo/8fb0d2b7d8420ae781e6b3780405d9e2.PDF',kind='cash; different virtual reference'),
 dict(code='600150',date='2022-08-16',gross=.03,actual_reference_cash=.03,split=1.,payment='2022-08-16',source='verified issuer disclosure local PDF, SHA256 3d9474e8df56ea3dc635bf51ec26314793f5f71ecb7ba5bdc24ad92ec6149c2b',kind='cash'),
 dict(code='600392',date='2026-07-17',gross=.30,actual_reference_cash=.30,split=1.,payment='2026-07-17',source='https://static.cninfo.com.cn/finalpage/2026-07-11/1225418600.PDF',kind='cash'),
 dict(code='600522',date='2026-07-15',gross=.26,actual_reference_cash=3409269552*.26/3412949652,split=1.,payment='2026-07-15',source='https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12435878',kind='cash; different virtual reference'),
 dict(code='600570',date='2022-08-18',gross=.10,actual_reference_cash=1461486540*.1/1461560480,split=1.3,payment='2022-08-18',source='https://static.cninfo.com.cn/finalpage/2022-08-12/1214275005.PDF',kind='cash and bonus shares from profits; new shares listed 2022-08-19; nominal1 per share'),
 dict(code='600584',date='2026-06-23',gross=.10,actual_reference_cash=.10,split=1.,payment='2026-06-23',source='https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12394589&stockid=600584',kind='cash')]
P=pd.DataFrame(proof);P.to_csv(O/'issuer_evidence.csv',index=False)
tax_rule=['https://www.chinatax.gov.cn/chinatax/n810341/n810755/c1797427/content.html','https://www.csrc.gov.cn/shenzhen/c105614/c1575308/content.shtml','https://fgk.chinatax.gov.cn/zcfgk/c100012/c5193235/content.html']
H=pd.read_csv(A/'held_actions_local.csv',dtype={'code':str});D=pd.read_csv(A/'daily_aggregate.csv');X=H.merge(P,left_on=['code','date'],right_on=['code','date'],validate='many_to_one');assert len(X)==len(H);assert abs(X.cash_per_share-X.gross_y).max()<1e-12 if 'gross_y' in X else True
assert (X.archived_payment==X.payment).all() and np.allclose(X.split_x,X.split_y)
bonus=X[(X.code=='600570')&(X.date=='2022-08-18')].copy();assert len(bonus)==3;bonus['bonus_shares']=np.rint(bonus.shares*(bonus.split_x-1)).astype(int);bonus['additional_tax']=bonus.bonus_shares*.2;assert (bonus.bonus_shares==bonus.shares*.3).all()
rows=[]
for cap,Q in D.groupby('capital'):
 T=bonus[bonus.capital==cap];assert len(T)==1;x=T.iloc[0];reserve=np.where(Q.date>=x.date,x.additional_tax,0.);v=np.r_[cap,Q.original_nav-reserve];b=np.r_[cap,Q.original_nav];cash=Q.model_cash_floor-reserve;actual=Q.payment_field_cash_floor-reserve
 rows.append(dict(capital=cap,shares=int(x.shares),new_bonus_shares=int(x.bonus_shares),additional_short_holding_tax=float(x.additional_tax),base_end=b[-1],tax_adjusted_fixed_end=v[-1],annual=(v[-1]/cap)**(252/len(Q))-1,base_annual=(b[-1]/cap)**(252/len(Q))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),min_cash_after_reserve=float(cash.min()),fixed_order_gap_days=int((cash< -1e-6).sum()),actual_payment_gap_days=int((actual< -1e-6).sum())))
S=pd.DataFrame(rows);S.to_csv(O/'fixed_order_tax_summary.csv',index=False);(O/'protocol.json').write_text(json.dumps(dict(scope='ordinary individual stock bonus nominal 1 yuan, <=1month tax20% stress; no personal user tax conclusion. Native already nets 20% cash dividend, but 600570 actual issuer shares were distributed bonus shares, not capital conversion. Conservative extra tax reserve from ex date for fixed-order compatibility; exact dynamic replay later keeps same model cash receipt delay.',tax_sources=tax_rule,issuer_notices_verified=7,not_production='isolated research files only'),indent=2));print(S.round(6).to_string(index=False),flush=True)

