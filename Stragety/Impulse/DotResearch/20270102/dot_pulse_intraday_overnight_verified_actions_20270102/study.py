from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_intraday_overnight_verified_actions_20270102';O.mkdir(exist_ok=True);P=R/'dot_pulse_intraday_overnight_rank_20270102'
s=(P/'generated.py').read_text(encoding='utf8').replace("OUT=ROOT/'dot_pulse_intraday_overnight_rank_20270102'","OUT=ROOT/'dot_pulse_intraday_overnight_verified_actions_20270102'")
old='listingdates={';assert s.count(old)==1;s=s.replace(old,"listingdates={('603179','2022-04-26'):(30,'2022-04-27'),('600850','2026-06-26'):(20,'2026-06-26'),")
old='ent=before*flow';assert s.count(old)==1;s=s.replace(old,"ent=before*flow*.8-(extra*.2 if (c,day)==('600570','2022-08-18') else 0.);assert ent>=-1e-8")
# Keep raw gross dividend for price reference; apply conservative 20% cash dividend tax and known stock gift nominal tax.
proof=[dict(code='603179',issuer_notice='2022-027',record='2022-04-25',ex='2022-04-26',first_trade='2022-04-27',payment='2022-04-26',gross_cash=.3,capital_reserve_transfer=.3,tax_on_transfer=0,source='https://pdf.dfcfw.com/pdf/H2_AN202204181560024959_1.pdf',exchange='https://static.sse.com.cn/disclosure/listedinfo/announcement/c/new/2022-04-19/603179_20220419_1_p3ZJgprk.pdf',sha=hashlib.sha256((P/'603179_20220419.pdf').read_bytes()).hexdigest()),dict(code='600850',issuer_notice='2026-024',record='2026-06-25',ex='2026-06-26',first_trade='2026-06-26',payment='2026-06-26',gross_cash=.16,capital_reserve_transfer=.2,tax_on_transfer=0,source='https://www.shecc.com/Files/202606/18/bd9c082d-3b2e-41de-a233-e4314d34b469.pdf')]
(O/'issuer_proof.json').write_text(json.dumps(proof,indent=2));(O/'protocol.json').write_text(json.dumps(dict(original_protocol=str(P/'protocol.json'),same_plans=True,change='issuer verified two listing dates, ordinary gross cash entitlement net 80%; 600570 confirmed stock dividend tax .2 per extra share, no tax on verified reserve transfer; price reference still gross original. Other split composition not independently verified, do not claim full tax audit. Keep abnormal quote guard and compare paired settled paths.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'verified_actions_and_tax','exec'),globals())
pd.testing.assert_frame_equal(pd.read_csv(P/'plans.csv'),pd.read_csv(O/'plans.csv'),check_dtype=False)
exec(compile((P/'diagnostic.py').read_text(encoding='utf-8-sig').replace("O=Path(__file__).parent","O=R/'dot_pulse_intraday_overnight_verified_actions_20270102'"),'verified_pair_diagnostic','exec'),globals())

