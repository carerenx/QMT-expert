from pathlib import Path
import json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adaptive_trigger_listing_verified_20270102';O.mkdir(exist_ok=True);p=R/'dot_adaptive_trigger_listing_diagnostic_20270102/generated.py';s=p.read_text(encoding='utf8');s=s.replace("O=R/'dot_adaptive_trigger_listing_diagnostic_20270102'","O=R/'dot_adaptive_trigger_listing_verified_20270102'")
proof=dict(code='000625',ex_date='2021-07-01',new_shares_per_10=4,first_trade='2021-07-01',ordinary_cash_per_share=.306,issuer_payment='2021-07-01',issuer_notice='2021-55, 2021-06-24',url='https://pdf.dfcfw.com/pdf/H2_AN202106231499570922_1.pdf',section='III, V, VI; A-share not B-share; unlimited newly transferred shares available July1')
(O/'issuer_proof.json').write_text(json.dumps(proof,indent=2))
s=s.replace("old_release=lc.release","assert ('000625','2021-07-01') not in lc.LISTINGS;lc.LISTINGS[('000625','2021-07-01')]=(4,'2021-07-01')\nold_release=lc.release")
s=s.replace("[(50000,'vol_both')]","[(50000,'vol_both'),(30000,'vol_both')]")
s=s.replace('planned=6,completed=6-len(issues)','planned=2,completed=2-len(issues)')
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'issuer_verified_adaptive_risk_replay','exec'),globals())

