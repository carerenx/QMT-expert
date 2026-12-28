from Stragety.MiniQMT_Stragety.DayT.DayT_v0708_OncePerCycle import OncePerCycle


def signal(policy, peak):
    for _ in range(10):
        policy.close(.875 * peak, peak, True, True, peak)
    return policy.orders(0, [0], [500], [0], 87)[0]


def test_breakout_releases_cap_but_not_second_trim():
    policy = OncePerCycle()
    assert signal(policy, 100) == -200
    assert policy.orders(1, [0], [400], [0], 87) == [-100]
    policy.close(101, 100, True, True, 101)
    assert policy.orders(2, [200], [300], [0], 102) == [200]
    assert signal(policy, 101) == 0


def test_cycle_exit_allows_new_plan():
    policy = OncePerCycle()
    assert signal(policy, 100) == -200
    policy.close(82, 100, True, False, 100)
    assert policy.orders(1, [-300], [300], [0], 82) == [-300]
    policy.close(101, 100, False, True, 0)
    assert signal(policy, 120) == -200
