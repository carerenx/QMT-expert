from Stragety.MiniQMT_Stragety.DayT.DayT_v0693_RecoveryAge import RecoveryAge


def test_clock_from_fill_and_release_only_at_arm():
    policy = RecoveryAge(60, 'both')
    policy.close(50, 100, False, True, 0)
    policy.orders(8, [400], [0], None, None)
    policy.close(49, 0, True, True, 0)
    policy.orders(11, [400], [0], None, None)
    policy.buy(50)
    policy.buy(45)
    assert policy.orders(70, [100], [400], None, None) == [100]
    assert policy.orders(71, [100], [400], None, None) == [-200]
    policy.close(51, 0, True, True, 0)
    assert policy.orders(72, [200], [300], None, None) == [-100]
    policy.close(90, 0, True, True, 90)
    assert policy.orders(73, [100], [200], None, None) == [100]
    assert policy.cycles[0]['reason'] == 'deep'
    assert policy.cycles[0]['arm'] == 73


def test_reason_filter_and_original_exit():
    policy = RecoveryAge(20, 'deep')
    policy.close(101, 100, False, True, 0)
    policy.orders(1, [300], [0], None, None)
    policy.buy(102)
    policy.close(90, 0, True, True, 0)
    assert policy.orders(21, [100], [300], None, None) == [100]
    assert policy.cycles[0]['reason'] == 'breakout'
    policy.close(75, 100, True, False, 100)
    assert policy.orders(22, [-300], [300], None, None) == [-300]


def test_no_action_before_fully_flat_recovery():
    policy = RecoveryAge(20, 'both')
    policy.close(50, 100, False, True, 0)
    policy.orders(1, [300], [100], None, None)
    policy.buy(50)
    policy.close(40, 0, True, True, 0)
    assert policy.orders(22, [0], [400], None, None) == [0]
    assert not policy.cycles


def test_reclaim_releases_once_without_repeated_sales():
    policy = RecoveryAge(60, 'both', release=True)
    policy.close(50, 100, False, True, 0)
    policy.orders(1, [400], [0], None, None)
    policy.buy(50)
    policy.close(49, 0, True, True, 0)
    assert policy.orders(61, [0], [400], None, None) == [-200]
    policy.close(50, 0, True, True, 0)
    assert policy.orders(62, [100], [200], None, None) == [100]
    policy.close(48, 0, True, True, 0)
    assert policy.orders(63, [0], [300], None, None) == [0]
