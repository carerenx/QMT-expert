"""Frozen horizon rule."""
import numpy as np
from breadth_core import baskets, sequence

def build(f,key="4_12_2.5_3",shift=0):
    fields = key.split("_")
    groups = baskets(f)
    start = f.m.adjusted[0].shift()
    current = start.to_numpy()*(1+f.index[0])
    low = current/start.shift(9).to_numpy()-1
    high = current/start.shift(2).to_numpy()-1
    flags = np.stack([low<-float(fields[0])/100,high>float(fields[2])/100])
    if shift:
        flags = np.roll(flags,shift,axis=1)
        flags[:,:shift] = False
    return sequence(flags,np.stack([groups["high"],groups["return"]]),np.array([int(fields[1]),int(fields[3])]),5)


