"""V228, V229: normal path checks and one-at-a-time receipt omission."""
from pathlib import Path
from tempfile import TemporaryDirectory
from main_data import ROOT
from missing_receipt_core import checkpoints,missing_case
from omission_core import load
from paired_replay_core import simulate
from single_rejection_core import history


def collect(pool,output,verify_stop=None):
    m = load(pool,output).market
    rows = []
    for rule in ("strict","sell"):
        with TemporaryDirectory(dir=output) as tmp:
            path = Path(tmp)/"account.db"
            frames = simulate(path,m,rule,"2021-01-06")
            for field,frame in frames.items():
                name = field+".csv"
                frame.to_csv(Path(tmp)/name,index=False)
                assert (Path(tmp)/name).read_bytes()==(ROOT/"v193"/pool/rule/name).read_bytes()
            evidence = history(path,frames)
            group = [missing_case(m,rule,initial,item,evidence,verify_stop) for initial,item in checkpoints(path)]
            assert len(group)==len(frames["orders"])+len(frames["fills"])
            assert sum(row["kind"]=="trade" for row in group)==len(frames["fills"])
            rows.extend(group)
            print(pool,rule,len(group),flush=True)
    return rows
