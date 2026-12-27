"""V226 and V227 share normal minute paths and isolated rejections."""
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from main_data import ROOT
from omission_core import load
from order_guard import active
from paired_replay_core import simulate
from rejection_experiment_core import first_batches
from single_rejection_core import experiment,history


def collect(pool,output,*,bounds=False):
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
            for initial in first_batches(path):
                for key in active(initial):
                    for lag in (1,2):
                        rows.append(experiment(m,rule,initial,evidence,key,lag,bounds=bounds))
            print(pool,rule,len(rows),flush=True)
    return rows
