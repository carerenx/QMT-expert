"""Cold-import and account-schema checks against the real Pipe bridge."""

from pathlib import Path
import subprocess
import sys
import textwrap


SOURCE = Path(__file__).resolve().parents[1] / 'integrations/bigqmt_pipe/src'


def run_check(code):
    result = subprocess.run(
        [sys.executable, '-c', 'import sys; sys.path.insert(0, %r)\n' % str(SOURCE)
         + textwrap.dedent(code)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr


def test_pipe_stock_classification_and_turnover():
    run_check('''
        from datetime import datetime
        from unittest.mock import Mock
        from bigqmt_signal_trader.xtquant_compat import BigQmtXtData
        api = BigQmtXtData(Mock())
        api._call = Mock(return_value={'stock':True,'index':True})
        assert api.get_instrument_type('000063.SZ') == {'stock':True,'index':False}
        assert api.get_instrument_type('000300.SH') == {'stock':False,'index':True}
        now = datetime.now()
        api.get_instrument_detail = Mock(return_value=dict(
            InstrumentID='000063', TradingDay=now.strftime('%Y%m%d'), FloatVolume=500000))
        api.get_last_volume = Mock(return_value=500000)
        tick = dict(timetag=now.strftime('%Y%m%d %H:%M:%S'), volume=100, pvolume=10000,
                    amount=100000, low=9, high=11)
        api.get_full_tick = Mock(return_value={'000063.SZ':tick})
        assert api.is_stock_type('000063.SZ','stock')
        assert api.get_turn_over_rate('000063.SZ') == .02
        tick['pvolume'] = 100
        try:
            api.get_turn_over_rate('000063.SZ')
        except ValueError:
            pass
        else:
            raise AssertionError('lot/share mismatch accepted')
        api.get_turnover_rate('000063.SZ')
        assert api._call.call_args.kwargs['stock_code'] == ['000063.SZ']
        api._call.return_value = 1
        assert api.get_contract_multiplier('601869.SH') == 1
        api._call.return_value = 2147483647
        try:
            api.get_contract_multiplier('601869.SH')
        except NotImplementedError:
            pass
        else:
            raise AssertionError('missing contract multiplier was used as a valid number')
    ''')


def test_pipe_local_snapshot_and_missing_data():
    run_check('''
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        import pandas as pd
        from bigqmt_signal_trader.xtquant_compat import BigQmtXtData, RpcServerRepliedError
        client = Mock(transport_name='pipe')
        api = BigQmtXtData(client)
        with TemporaryDirectory() as tmp:
            api.get_deployment_info = Mock(return_value={'qmt_python_dir': tmp})
            folder = Path(tmp)/'datadir'
            (folder/'Weight').mkdir(parents=True)
            sector = folder/'Sector'/'group'
            sector.mkdir(parents=True)
            (sector/'name').write_text('601869.SH')
            (sector/'sectorConfig.xml').write_text('metadata')
            assert api.get_sector_list(allow_local=True)==['name']
            assert api.get_sector_info('name',allow_local=True).category.tolist()==['group']
            file = folder/'Weight'/'sectorWeightData.txt'
            file.write_text('SH000300;601869.SH,100;')
            assert api.get_index_weight('000300.SH',allow_local=True)=={'601869.SH':100}
            file.write_text('SH000300;601869.SH,20;')
            try:
                api.get_index_weight('000300.SH',allow_local=True)
            except ValueError:
                pass
            else:
                raise AssertionError('partial weights accepted')
        client.call.return_value = pd.DataFrame({'index':[20261225],'tot_assets':[None]})
        assert api.get_financial_data(['601869.SH']).empty
        client.call.return_value['tot_assets'] = 0
        assert not api.get_financial_data(['601869.SH']).empty
        client.call.side_effect = RpcServerRepliedError('whole-quote push subscription is not configured on this server')
        assert api.quote_subscription_status()['configured'] is False
        client.call.side_effect = TimeoutError()
        try:
            api.quote_subscription_status()
        except TimeoutError:
            pass
        else:
            raise AssertionError('unrelated timeout suppressed')
    ''')


def test_order_and_cancel_mapping_offline_no_transport():
    run_check('''
        from types import SimpleNamespace
        from unittest.mock import Mock
        from xtquant.xttrader import XtQuantTrader

        # Skip constructor and all transport initialization. Only an in-memory mock exists.
        trader = XtQuantTrader.__new__(XtQuantTrader)
        rpc = Mock()
        trader.client = SimpleNamespace(account_id="offline", call=rpc)
        args = ("offline", "TEST.SH", 23, 100, 11, 1.0, "audit", "tag")
        rpc.return_value = {"order_sys_id": "-1"}
        assert trader.order_stock(*args) == -1
        assert rpc.call_args.args[0] == "order_stock"
        assert rpc.call_args.args[1]["order_volume"] == 100
        rpc.return_value = {"order_sys_id": "123"}
        assert int(trader.order_stock(*args)) == 123
        assert trader.order_stock_result(*args, wait_settlement=False)["order_sys_id"] == "123"
        assert rpc.call_args.args[1]["wait_settlement"] is False
        rpc.return_value = {"success": False}
        assert trader.cancel_order_stock("offline", "123") == -1
        rpc.return_value = {"success": True}
        assert trader.cancel_order_stock_sysid("offline", "SH", "123") == 0
        assert rpc.call_args.args[1]["order_sysid"] == "123"
        rpc.return_value = [{"success": True}]
        for method, field in [("order_stock_batch", "orders"), ("cancel_order_stock_batch", "items")]:
            item = {"order_remark": "tag", "order_sysid": "123"}
            assert getattr(trader, method)("offline", [item]) == rpc.return_value
            assert rpc.call_args.args[0] == method
            assert rpc.call_args.args[1][field] == [dict(item, account_id="offline")]
        trader.passorder(23, 1101, "offline", "TEST.SH", 11, 1.0, 100, dry_run=True)
        assert rpc.call_args.args[0] == "passorder"
        assert rpc.call_args.args[1]["dry_run"] is True
    ''')


def test_account_infos_provides_miniqmt_names_and_preserves_native_fields():
    run_check('''
        from types import SimpleNamespace
        from xtquant.xttrader import XtQuantTrader
        trader = XtQuantTrader.__new__(XtQuantTrader)
        trader._server_account_type = 'STOCK'
        trader._declared_account_type = ''
        rows = [{'m_strAccountID': '12345', 'm_dBalance': 100.0},
                {'account_id': '67890', 'account_type': 3}]
        trader.client = SimpleNamespace(account_id='12345', call=lambda *a, **k: rows)
        infos = trader.query_account_infos()
        assert infos[0].account_id == '12345'
        assert infos[0].account_type == 2
        assert infos[0].m_dBalance == 100.0
        assert infos[1].account_id == '67890'
        assert infos[1].account_type == 3
        trader.client.call = lambda *a, **k: []
        assert trader.query_account_infos() == []
        trader.client.call = lambda *a, **k: [{'m_dBalance': 100.0}]
        try:
            trader.query_account_infos()
        except ValueError:
            pass
        else:
            raise AssertionError('must not invent an account for a malformed row')
    ''')


def test_transport_package_does_not_eagerly_import_factory():
    run_check('''
        import importlib
        import types
        # Isolate the transport imports from the root package's eager exports.
        root = types.ModuleType('bigqmt_signal_trader')
        root.__path__ = [sys.path[0] + '/bigqmt_signal_trader']
        sys.modules[root.__name__] = root
        package = importlib.import_module('bigqmt_signal_trader.transports')
        assert callable(package.build_transport)
        assert 'bigqmt_signal_trader.transports.factory' not in sys.modules
        importlib.import_module('bigqmt_signal_trader.transports.factory')
        assert 'bigqmt_signal_trader.transports.redis_transport' not in sys.modules
    ''')


def test_cold_factory_and_pipe_imports_can_run_concurrently():
    run_check('''
        import importlib
        import threading
        import types
        root = types.ModuleType('bigqmt_signal_trader')
        root.__path__ = [sys.path[0] + '/bigqmt_signal_trader']
        sys.modules[root.__name__] = root
        errors = []
        barrier = threading.Barrier(2)
        def load(name):
            try:
                barrier.wait(timeout=5)
                importlib.import_module(name)
            except BaseException as exc:
                errors.append(exc)
        threads = [threading.Thread(target=load, args=(name,), daemon=True) for name in (
            'bigqmt_signal_trader.transports.factory',
            'bigqmt_signal_trader.transports.pipe_push_channel')]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=8)
        assert not any(thread.is_alive() for thread in threads), 'import deadlock'
        assert not errors, errors
    ''')
