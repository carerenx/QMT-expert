"""Isolated size-index versus synchronized pulse, known-1030 actual ETF replay."""
from pathlib import Path
from decimal import Decimal
import argparse,hashlib,importlib.util,json,math
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("v",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def freeze(cl,adj,bars,actions,quality):
 D=cl.index.tolist();codes=("510300","510500");raw=[];qadj=[];valid=[]
 for j in range(len(D)):
  ms=[];qs=[];vv=[]
  for c in codes:
   b=bars[c][j,11];a=adj[c].to_numpy();x=cl[c].to_numpy();cash,split,_=actions[c].get(D[j],(0.,1.,None));ref=(x[j-1]-cash)/split if j else np.nan
   good=bool(j>=10 and quality[c][j] and np.isfinite(b).all() and b[3]>0 and b[4]>0 and ref>0 and b[2]-.002<=b[5]/b[4]<=b[1]+.002)
   if not good:ms.append("unknown");qs.append(np.nan);vv.append(False);continue
   quote=a[j-1]*b[3]/ref;v=Decimal(str(quote));mode="dip" if v*25<Decimal(str(a[j-10]))*24 else "jump" if v*40>Decimal(str(a[j-3]))*41 else "none"
   ms.append(mode);qs.append(quote);vv.append(True)
  raw.append(ms);qadj.append(qs);valid.append(vv)
 rows=[];lock=-1
 for j in range(15,len(D)-18):
  if j<=lock or not all(valid[j]):continue
  a,b=raw[j];tr=[x in ("dip","jump") for x in (a,b)]
  if not any(tr):continue
  if all(tr) and a!=b:rows.append(dict(date=D[j],j=j,mode="contradictory",state="opposite",trigger="",hold=0,signal1030=np.nan));continue
  mode=a if tr[0] else b;hold=12 if mode=="dip" else 3
  if all(tr):state="synchronized";trigger="510300";signal=qadj[j][0]
  else:
   k=0 if tr[0] else 1;other=1-k;prior=[x[other] for x in raw[j-5:j]]
   state=("isolated_large" if k==0 else "isolated_mid") if all(x=="none" for x in prior) else "recent_cross"
   trigger=codes[k];signal=qadj[j][k]
  rows.append(dict(date=D[j],j=j,mode=mode,state=state,trigger=trigger,hold=hold,signal1030=signal));lock=j+hold+5
 return pd.DataFrame(rows),pd.DataFrame(dict(date=D,large=[x[0] for x in raw],mid=[x[1] for x in raw]))

