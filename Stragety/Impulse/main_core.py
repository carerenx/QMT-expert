"""沪深主板分钟行情、账户和验证。"""
import hashlib
import numpy as np
import pandas as pd
from main_data import DATA, OUT, FUNDS, STOCKS, primary, times, check
from slice_core import replay
from verify_slices import verify


class Market:
    def __init__(self):
        names = set()
        for line in (DATA/"manifest.txt").read_text().splitlines():
            digest = line.split()[0]
            name = line.split()[1]
            assert hashlib.sha256((DATA/name).read_bytes()).hexdigest()==digest
            names.add(name)
        audit = pd.read_csv(DATA/"audit.csv",dtype={"code":str})
        assert audit.code.tolist()==FUNDS+STOCKS
        assert not audit.reason.fillna("").str.contains("Errno").any()
        self.codes = audit.loc[audit.accepted,"code"].tolist()
        assert self.codes[0]=="510300" and all(map(primary,self.codes[1:]))
        assert names=={"audit.csv","actions.csv","calendar.csv"}|{code+".pq" for code in self.codes}
        self.days = pd.DatetimeIndex(pd.read_csv(DATA/"calendar.csv",parse_dates=["date"]).date)
        index = times(self.days)
        shape = (len(self.days),len(self.codes))
        self.bars = np.empty((shape[0],241,shape[1],6))
        for j,code in enumerate(self.codes):
            d = pd.read_parquet(DATA/(code+".pq")).set_index("timestamp")
            self.bars[:,:,j] = check(d,code,index)
        self.split = np.ones(shape)
        self.pay = np.zeros(shape,dtype=int)
        gross = np.zeros(shape)
        actions = pd.read_csv(DATA/"actions.csv",dtype={"code":str})
        assert not actions.duplicated(["code","date"]).any()
        for x in actions.itertuples():
            j = self.codes.index(x.code)
            i = self.days.get_loc(x.date)
            gross[i,j] = x.cash
            self.split[i,j] = x.split
            self.pay[i,j] = self.days.get_loc(x.payment)
        self.div = gross.copy()
        self.div[:,1:] *= .8
        self.close = self.bars[:,-1,:,3]
        self.reference = np.roll(self.close,1,axis=0)
        self.reference[0] = self.close[0]
        self.reference = (self.reference-gross)/self.split
        self.adjusted = pd.DataFrame(self.close/self.reference).cumprod()
        self.amount = pd.DataFrame(self.bars[:,:,:,5].sum(axis=1))
        self.levies = np.full((shape[0],2,shape[1]),.00002)
        self.levies[:,1] += np.where(self.days<"2023-08-28",.001,.0005)[:,None]
        self.levies[:,:,0] = 0


def curve(m,plan,start=2021,stop=None):
    return replay(m,plan,start,100000,12,"normal",stop=stop,return_curve=True,execution="directional")


def metrics(m,plan):
    nav = curve(m,plan)
    years = (nav.index[-1]-m.days[m.days.searchsorted("2021")-1]).days/365.25
    path = np.r_[100000,nav]
    ends = nav.groupby(nav.index.year).last()
    return dict(cagr=(path[-1]/100000)**(1/years)-1,drawdown=(path/np.maximum.accumulate(path)-1).min(),
                **{"end"+str(y):v for y,v in ends.items()})


def account(m,plan,folder,benchmark=False):
    folder.mkdir(parents=True,exist_ok=True)
    first = m.days.searchsorted("2021")
    assert plan.shape==(len(m.days),len(m.codes)+2)
    assert np.all((plan[:,:-1]>=-1)&(plan[:,:-1]<len(m.codes)))
    assert benchmark or not (plan[first:,:-1]==0).any()
    rows = []
    for year in (2021,2024):
        for scenario in ("normal","double","adverse"):
            rows.append(replay(m,plan,year,100000,12,scenario,folder,execution="directional"))
    results = pd.DataFrame(rows)
    for row in results.itertuples():
        verify(m,row,folder,execution="directional")
    results.to_csv(folder/"summary.csv",index=False)
    codes = m.codes+["cash"]
    frame = pd.DataFrame(np.array(codes)[plan[first:,:-1]],index=m.days[first:],columns=codes)
    frame.insert(0,"minute",plan[first:,-1])
    frame.to_csv(folder/"decisions.csv",index_label="day")
    print(folder.name,results.cagr.round(4).tolist(),round(results.drawdown.iloc[0],4),flush=True)


class Breadth:
    def __init__(self,m,excluded=()):
        self.market = m
        prior = m.adjusted.shift()
        eligible = m.amount.shift().rolling(20).median().ge(1e8)
        eligible[0] = False
        for code in excluded:
            eligible[m.codes.index(code)] = False
        self.mask = eligible.to_numpy()
        self.ratios = {}
        self.gates = {"always":np.ones(len(prior),dtype=bool)}
        for days in (5,10,20,40,60,120,200):
            ratio = (prior/prior.shift(days))
            self.ratios[days] = ratio.to_numpy()
            breadth = (prior>prior.rolling(days).mean()).where(eligible).mean(axis=1)
            self.gates["ma"+str(days)] = (prior[0]>prior[0].rolling(days).mean()).to_numpy()
            if days in (20,60,120):
                lock = pd.Series(np.where(breadth>.55,1.,np.where(breadth<.35,0.,np.nan)))
                self.gates["wide"+str(days)] = lock.ffill().fillna(0).to_numpy(dtype=bool)

    def strength(self,lengths):
        return np.median([self.ratios[k]/self.ratios[k][:,:1] for k in lengths],axis=0)

    def plan(self,raw,gate,entry,hold,gap,minute=30):
        scores = np.where(self.mask & np.isfinite(raw),raw,-1)
        top = scores.max(axis=1)
        best = scores.argmax(axis=1)
        enter = gate & (top>entry)
        keep = (scores>hold) & gate[:,None]
        switch = enter[:,None] & (~keep | (top[:,None]>scores*gap))
        result = np.full((len(raw),raw.shape[1]+2),-1,dtype=np.int16)
        result[:,:-2] = np.where(switch,best[:,None],np.where(keep,np.arange(raw.shape[1]),-1))
        result[:,-2] = np.where(enter,best,-1)
        result[:,-1] = minute
        return result

def rotate(scores,keep,gate,minute,gap):
    top = scores.max(axis=1)
    best = scores.argmax(axis=1)
    enter = gate & (top>0)
    result = np.full((len(gate),scores.shape[1]+2),-1,dtype=np.int16)
    result[:,-2] = np.where(enter,best,-1)
    result[:,:-2] = np.where(keep,np.arange(scores.shape[1]),result[:,-2,None])
    if gap is not None:
        switch = enter[:,None] & (top[:,None]>gap)
        np.copyto(result[:,:-2],best[:,None].astype(np.int16),where=switch)
    result[:,-1] = minute
    return result


def search(m,folder,iterator):
    folder.mkdir(parents=True,exist_ok=True)
    rows = []
    winners = {}
    for name,plan in iterator:
        result = metrics(m,plan)
        rows.append(dict(key=name,**result))
        for criterion in ("cagr","end2023"):
            if criterion not in winners or result[criterion]>winners[criterion][0]:
                winners[criterion] = (result[criterion],name,plan.copy())
    table = pd.DataFrame(rows).set_index("key")
    assert table.index.is_unique
    table.to_csv(folder/"grid.csv")
    print(len(table),table.nlargest(8,"cagr").iloc[:,:2],flush=True)
    for value,key,plan in winners.values():
        account(m,plan,folder/key)
    return table


class Pulse(Breadth):
    def intraday(self,minute):
        m = self.market
        mark = m.bars[:,minute,:,3]
        change = mark/m.reference
        relative = change/change[:,:1]
        bounce = mark/m.bars[:,1,:,0]
        mask = self.mask & (change<1.095) & (change>.905) & (m.bars[:,minute,:,4]>0)
        return change,relative,bounce,mask

    def scenarios(self):
        for minute in (30,90,180):
            values = self.intraday(minute)
            change = values[0]
            relative = values[1]
            bounce = values[2]
            mask = values[3]
            tests = {"all":mask,"dip":mask&(relative<.99),"up":mask&(relative>1.01),
                     "recover":mask&(change<1.02)&(bounce>1),"quiet":mask&(abs(relative-1)<.015),
                     "drive":mask&(bounce>1.015)}
            for lengths in [(5,10,20),(10,20,40),(20,40,60)]:
                raw = self.strength(lengths)
                for method,condition in tests.items():
                    for entry in (1.05,1.15):
                        scores = np.where(condition & (raw>entry),raw,-1)
                        for regime in ("always","wide20","wide60"):
                            gate = self.gates[regime]
                            for hold in (.93,1.03):
                                keep = self.mask & (raw>hold) & gate[:,None]
                                for gap in (None,1.2):
                                    key = f"{minute}_{lengths[0]}_{method}_{entry}_{regime}_{hold}_{gap}"
                                    yield key,rotate(scores,keep,gate,minute,None if gap is None else raw*gap)

class Breakout(Pulse):
    def scenarios(self):
        prior = self.market.adjusted.shift()
        retreat = (prior/prior.rolling(20).max()).to_numpy()
        for minute in (30,90):
            values = self.intraday(minute)
            change = values[0]
            relative = values[1]
            bounce = values[2]
            mask = values[3]
            for lengths in [(5,10,20),(10,20,40)]:
                raw = self.strength(lengths)
                for drive in (0,1,1.5,2,3):
                    trigger = mask & (bounce>1+drive/100)
                    for entry in (1.05,1.10,1.15):
                        scores = np.where(trigger & (raw>entry),raw,-1)
                        for regime in ("wide20","wide60"):
                            gate = self.gates[regime]
                            for stop in (0,.75,.85,.90):
                                valid = self.mask & (raw>.93) & (retreat>=stop)
                                for extend in (False,True):
                                    keep = valid if extend else valid & gate[:,None]
                                    key = f"{minute}_{lengths[0]}_{drive}_{entry}_{regime}_{stop}_{int(extend)}"
                                    yield key,rotate(scores,keep,gate,minute,None)

class Opening(Pulse):
    def candidates(self,minute):
        values = self.intraday(minute)
        change = values[0]
        relative = values[1]
        bounce = values[2]
        mask = values[3]
        spent = pd.DataFrame(self.market.bars[:,:minute+1,:,5].sum(axis=1))
        median = spent.shift().rolling(20).median()
        turnover = (spent/median).to_numpy()
        tests = {"free":mask,"volume":mask & (turnover>1.5),"cap":mask & (turnover<3)}
        return bounce,tests

    def scenarios(self):
        raw = self.strength((5,10,20))
        gate = self.gates["wide20"]
        for minute in (15,25,30,45,60):
            values = self.candidates(minute)
            bounce = values[0]
            tests = values[1]
            for drive in (2,2.5,3,3.5,4,4.5,5):
                for mode,mask in tests.items():
                    trigger = mask & (bounce>1+drive/100)
                    for entry in (105,110,115):
                        scores = np.where(trigger & (raw>entry/100),raw,-1)
                        for hold in (88,93,98,103):
                            keep = self.mask & (raw>hold/100) & gate[:,None]
                            key = f"{minute}_{drive}_{mode}_{entry}_{hold}"
                            yield key,rotate(scores,keep,gate,minute,None)

class Regime(Opening):
    def breadth(self,period):
        prior = self.market.adjusted.shift()
        return (prior>prior.rolling(period).mean()).where(self.mask).mean(axis=1)

    def regime(self,breadth,high,low):
        latch = pd.Series(np.where(breadth>high/100,1.,np.where(breadth<low/100,0.,np.nan)))
        return latch.ffill().fillna(0).to_numpy(dtype=bool)

    def scenarios(self):
        raw = self.strength((5,10,20))
        values = self.intraday(30)
        change = values[0]
        relative = values[1]
        bounce = values[2]
        mask = values[3]
        scores = np.where(mask & (bounce>1.03) & (raw>1.1),raw,-1)
        for period in (10,15,20,30,40,60):
            breadth = self.breadth(period)
            for high in (45,50,55,60,65):
                for low in (20,25,30,35,40):
                    gate = self.regime(breadth,high,low)
                    for hold in (75,80,85,88,93,98):
                        keep = self.mask & (raw>hold/100) & gate[:,None]
                        key = f"{period}_{high}_{low}_{hold}"
                        yield key,rotate(scores,keep,gate,30,None)

class Rebound(Regime):
    def base(self):
        raw = self.strength((5,10,20))
        gate = self.gates["wide20"]
        values = self.intraday(30)
        change = values[0]
        relative = values[1]
        bounce = values[2]
        mask = values[3]
        scores = np.where(mask & (bounce>1.03) & (raw>1.1),raw,-1)
        keep = self.mask & (raw>.88) & gate[:,None]
        return rotate(scores,keep,gate,30,None)

    def defense(self):
        prior = self.market.adjusted.shift()
        values = self.intraday(30)
        change = values[0]
        relative = values[1]
        bounce = values[2]
        mask = values[3]
        off = ~self.gates["wide20"]
        for period in (3,5,10):
            past = (prior/prior.shift(period)).to_numpy()
            market = pd.DataFrame(past).where(self.mask).median(axis=1).to_numpy()
            measures = {"weak":1/past,"strong":past,"bounce":bounce,"recover":bounce/past}
            for hurdle in (.98,1.,1.01,1.02):
                confirmed = mask & (bounce>hurdle)
                for method,score in measures.items():
                    eligible = np.where(confirmed,score,-1)
                    best = eligible.argmax(axis=1)
                    available = eligible.max(axis=1)>0
                    for loss in (3,5,7):
                        dates = np.flatnonzero(off & (market<1-loss/100) & available)
                        for length in (1,2,3,5):
                            target = np.full(len(off),-1,dtype=np.int16)
                            for i in dates:
                                if target[i]>=0:
                                    continue
                                for k in range(i,min(i+length,len(off))):
                                    if not off[k]:
                                        break
                                    target[k] = best[i]
                            key = f"{period}_{hurdle}_{method}_{loss}_{length}"
                            yield key,target

    def scenarios(self):
        base = self.base()
        for name,target in self.defense():
            trial = base.copy()
            on = target>=0
            trial[on,:-1] = target[on,None]
            yield name,trial

class Cascade(Rebound):
    def setup(self):
        prior = self.market.adjusted.shift()
        self.past = {}
        self.hits = {}
        for days,loss in [(3,3),(5,4),(10,5),(20,8)]:
            past = (prior/prior.shift(days)).to_numpy()
            self.past[days] = past
            market = pd.DataFrame(past).where(self.mask).median(axis=1).to_numpy()
            self.hits[days] = market<1-loss/100
        self.past[0] = np.median(list(self.past.values()),axis=0)
        self.off = ~self.gates["wide20"]
        self.bull = self.base()
        values = self.intraday(30)
        self.change = values[0]
        self.relative = values[1]
        self.bounce = values[2]
        self.liquid = values[3]

    def make(self,trigger,best,length):
        result = self.bull.copy()
        end = 0
        for i in np.flatnonzero(self.off & trigger & (best>0)):
            if i<end:
                continue
            end = i
            while end<min(i+length,len(trigger)) and self.off[end]:
                end += 1
            result[i:end,:-1] = best[i]
        return result

    def scenarios(self):
        self.setup()
        triggers = {}
        for periods in [(3,10),(3,5,10),(5,10,20),(3,5,10,20)]:
            hits = np.sum([self.hits[k] for k in periods],axis=0)
            for count in (1,2):
                name = "-".join(map(str,periods))+"x"+str(count)
                triggers[name] = hits>=count
        for days,past in self.past.items():
            for hurdle in (.98,1.):
                for weight in (0,1):
                    score = np.where(self.liquid & (self.bounce>hurdle),self.bounce**weight/past,-1)
                    best = score.argmax(axis=1)
                    for name,trigger in triggers.items():
                        for length in (3,5,7,10):
                            key = f"{name}_{days}_{hurdle}_{weight}_{length}"
                            yield key,self.make(trigger,best,length)

class Release(Cascade):
    def initialize(self):
        self.setup()
        self.trigger = self.off & (self.hits[3] | self.hits[10])
        self.mark = self.market.adjusted.shift().to_numpy()*self.change

    def selections(self,hurdle,weight):
        valid = self.liquid & (self.bounce>hurdle)
        return np.where(valid,self.bounce**weight/self.past[5],-1).argmax(axis=1)

    def release(self,best,length,take):
        result = self.bull.copy()
        resume = 0
        for i in np.flatnonzero(self.trigger & (best>0)):
            if i<resume:
                continue
            j = best[i]
            end = i
            resume = i
            while end<min(i+length,len(best)) and self.off[end]:
                if take and self.mark[end,j]>=self.mark[i,j]*(1+take/100):
                    resume = end+1
                    break
                end += 1
                resume = end
            result[i:end,:-1] = j
        return result

    def scenarios(self):
        self.initialize()
        for hurdle in (.94,.96,.97,.98,.99,1.):
            for weight in (0,.5,1,1.5,2):
                best = self.selections(hurdle,weight)
                for length in (5,6,7,8,9,10,12):
                    for take in (0,5,10,15):
                        key = f"{hurdle}_{weight}_{length}_{take}"
                        yield key,self.release(best,length,take)

def fixed(m,excluded=()):
    study = Release(m,excluded)
    study.initialize()
    return study.release(study.selections(.97,1.5),8,0)


def execute(m,plan,folder,length,rate,year=2021,scenario="normal",capital=100000):
    folder.mkdir(parents=True,exist_ok=True)
    assert not (plan[:,:-1]==0).any()
    assert plan[:,:-1].min()>=-1 and plan[:,:-1].max()<len(m.codes)
    row = replay(m,plan,year,capital,length,scenario,folder,execution="directional",participation=rate)
    verify(m,next(pd.DataFrame([row]).itertuples()),folder,execution="directional",participation=rate)
    name = f"{year}_{capital}_{length}_{scenario}"
    trades = pd.read_csv(folder/(name+".csv"),dtype={"code":str})
    assert trades.code.map(primary).all()
    return {"rate":rate,**row}
