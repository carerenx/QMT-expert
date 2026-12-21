import numpy as np
import pandas as pd
from backtest.fiber_choice import EarlyRelease, inventory, rankings
from backtest.fiber_choice import BankChoice, ReservedChoice, Secondary, select, allocation, CODES, cost
from test_fiber_secondary import bank
from test_fiber_carry import bars


def test_reference_inventory_includes_no_trade_days_and_partial_fills():
    trades = pd.DataFrame(dict(day=['02','03','05'],shares=[0,100,300]))
    assert inventory(trades,{'01','02','03','04','05'}).tolist()==[200,0,100,100,300]
    assert inventory(trades.iloc[:0],{'01'}).tolist()==[200]


def test_strength_excludes_ineligible_leader_and_does_not_buy_empty_pool():
    first = bank()
    second = bank()
    first.update(momentum=np.array([.10,.10,.10]),risk=np.full(3,.016))
    second.update(momentum=np.array([.05,.05,.05]),risk=np.full(3,.012))
    first['eligible'][1:] = False
    second['eligible'][2] = False
    choices = rankings({'A':first,'B':second})
    assert choices['strong'].tolist()==[0,1,0]
    assert choices['quiet'].tolist()==[1,1,0]
    legs = [Secondary(first,.5),Secondary(second,.5)]
    policy = BankChoice(legs,choices['strong'],False)
    assert policy.session(2,10000.,0,False,0)[0]==10000.
    assert all(not leg.orders for leg in legs)


def test_release_stays_locked_until_main_target_returns():
    for price in (55.,95.):
        gate = EarlyRelease()
        assert not gate.exit_bank(False,80.,100.)
        assert gate.exit_bank(False,price,100.)
        assert gate.exit_bank(False,75.,100.)
        assert gate.exit_bank(True,101.,0.)
        assert not gate.exit_bank(False,80.,100.)


def test_release_frees_cash_before_reentry_without_advancing_main_buy():
    b = bars()
    for key in ('mark','open','close','volume','previous','div'):
        b[key] = np.repeat(b[key],2,axis=0)
    b['days'] = np.array(['20250102','20250103','20250106','20250107','20250108','20250109'])
    b['history'] = pd.Series([40.]*59+[100.,80.,80.,95.,90.,101.])
    b['eligible'] = np.ones(6,dtype=bool)
    leg = Secondary(b,1.)
    policy = BankChoice([leg],[0]*6,True)
    _,trades,_ = cost.run(b,cost.PARAMS.assign(window=2),trace=True,strict_volume=True,
                          secondary=policy,release=EarlyRelease())
    assert [order['day'] for order in leg.orders]==['20250106','20250107']
    assert trades.day.tolist()==['20250103','20250109']
    assert trades.quantity.tolist()==[-200,200]


def test_selection_filters_before_ranking_and_breaks_ties_by_code_order():
    banks = {code:bank() for code in CODES}
    for j,b in enumerate(banks.values()):
        b['risk'] = np.array([.015,.015,.014-j*.001])
    banks[CODES[0]]['eligible'][1] = False
    assert select(banks).tolist()==[0,1,2]
    for b in banks.values():
        b['eligible'][2] = False
    assert select(banks,True).tolist()==[1,1,1]


def test_reserve_covers_buffered_lot_and_fee_before_secondary_purchase():
    assert allocation(4000.,40.)==0.
    assert np.isclose(allocation(10000.,40.)*10000,10000-4400-5-.044)
    leg = Secondary(bank(),1.)
    policy = ReservedChoice([leg],[0]*3,True)
    policy.quotes = [40.,10.,10.]
    cash = policy.session(0,10000.,0,False,0)[0]
    assert cash>=4405.044 and leg.shares==100
    policy.session(1,cash,0,False,0)
    assert len(leg.orders)==1


def test_no_mid_position_switch_and_deferred_partial_proceeds():
    legs = [Secondary(bank(),1.) for _ in CODES]
    policy = BankChoice(legs,[0,1,2],True)
    cash = policy.session(0,10000.,0,False,0)[0]
    legs[0].bank['volume'][1,1] = 100
    legs[0].bank['div'][1] = .25
    cash1,marks,fee = policy.session(1,cash,0,True,0)
    assert np.isclose(cash1,cash+50.)
    assert np.isclose(policy.pending,4000.-fee)
    assert np.isclose(cash1+marks[0],cash+8050.)
    assert np.isclose(cash1+marks[1],cash+8050.-fee)
    cash2 = policy.session(2,cash1,0,True,0)[0]
    assert np.isclose(cash2,cash1+4000.-fee)
    assert [leg.shares for leg in legs]==[0,0,0]
    assert not legs[1].orders and not legs[2].orders


def test_delay_changes_purchasing_power_without_erasing_terminal_cash():
    b = bars()
    for delayed in [True,False]:
        policy = BankChoice([Secondary(bank(),1.)],[0]*3,delayed)
        result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,
                                       instructions=np.array([0,0,2]),secondary=policy)
        assert result.shares.iat[0]==(0 if delayed else 200)
        assert np.isclose(result.end.iat[0],curve[-1])
        if delayed:
            assert len(trades)==1 and policy.pending>7900.
            assert np.isclose(curve[-1],trades.cash.iat[0]-sum(o['fee'] for o in policy.legs[0].orders))


def test_new_choice_only_after_flat():
    legs = [Secondary(bank(),.5) for _ in CODES]
    policy = BankChoice(legs,[0,1,2],False)
    cash = policy.session(0,10000.,0,False,0)[0]
    cash = policy.session(1,cash,0,False,0)[0]
    assert [leg.shares for leg in legs]==[100,0,0]
    policy.session(2,cash,0,True,0)
    assert legs[0].orders[-1]['qty']==-100
