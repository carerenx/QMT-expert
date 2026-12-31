"""python tools/qmt_read_audit.py  |  Read-only Big QMT Pipe smoke and consistency audit."""
import ast
from collections import Counter
import csv
from datetime import datetime
import importlib.util
import inspect
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.qmt_quote_reference import valid_limits
OUT = ROOT / 'output/qmt_api_audit'
OUT.mkdir(parents=True, exist_ok=True)
NATIVE = importlib.util.find_spec('xtquant')
SRC = ROOT / 'integrations/bigqmt_pipe/src'
sys.path.insert(0, str(SRC))
from bigqmt_signal_trader import redis_rpc as rpc
from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
from xtquant.xttype import StockAccount

cfg = load_client_config()
account = str(cfg['account_id'])
ids = [s.strip() for s in (ROOT/'trading_account.txt').read_text(encoding='utf-8-sig').splitlines() if s.strip().isdigit()]
if cfg['redis_config']['transport'] != 'pipe' or ids != [account]:
    raise SystemExit('Pipe configuration/account mismatch')
trader, data = configure(account_id=account)
acc = StockAccount(account)
client = trader.client
original = client.call
routes = {}
active = ''
start = datetime.now()
# READ_METHODS also includes sector writes, downloads and subscriptions.
def read(method, params=None, account_id=None, timeout_seconds=None, use_formula=True, request_id=None):
    name = rpc.METHOD_ALIASES.get(method, method)
    if not (name.startswith(('get_', 'query_')) or name in {
        'ping','probe_capabilities','bsm_price','bsm_iv','datetime_to_timetag',
        'timetag_to_datetime','is_stock_type','describe_trade_detail_fields',
        'reload_status','quote_subscription_status'}):
        raise RuntimeError('blocked non-query ' + name)
    if name in rpc.ORDER_METHODS or name not in rpc.READ_METHODS:
        raise RuntimeError('unrecognized ' + name)
    routes.setdefault(active, set()).add(name)
    return original(method, params, account_id=account_id, timeout_seconds=6,
                    use_formula=False, request_id=request_id)

client.call = read
if data.client is not client:
    data.client.call = read
results = {}
values = {}
sampled_at = {}

def brief(v):
    if v is None:
        return '空值', 'None'
    if hasattr(v, 'shape'):
        return ('空值' if not v.size else '有返回'), str(v.shape)
    if isinstance(v, (dict, list, set, tuple, str)):
        if not len(v):
            return '空值', type(v).__name__
        if isinstance(v,dict) and all(brief(x)[0]=='空值' for x in v.values()):
            return '空值','容器内均为空'
        return '有返回', type(v).__name__ + ' 数量=' + str(len(v))
    if isinstance(v, (int,float)) and v == 0:
        return '待核','零值'
    return '有返回', type(v).__name__

def probe(name, fn, *args, **kwargs):
    global active
    active = name
    before = time.monotonic()
    try:
        value = fn(*args, **kwargs)
        sampled_at[name] = datetime.now()
        values[name] = value
        status, note = brief(value)
    except Exception as e:
        msg = str(e).replace(account,'***')
        msg = re.sub(r'\d{7,}', '***', msg)
        status = '调用异常'
        note = type(e).__name__ + ': ' + msg.split('\n')[0][:140]
    results[name] = [status,note,round((time.monotonic()-before)*1000)]
    print(name, status, flush=True)
    time.sleep(.13)
    return values.get(name)

ping = probe('ping',read,'ping')
if not ping or not ping.get('pong') or str(ping.get('account_id')) != account or ping.get('account_type') != 'STOCK':
    raise SystemExit('Unexpected server or account type')
results['ping'][:2] = ['样本通过','账号与类型一致，版本 '+str(ping['version'])]
caps = probe('probe_capabilities',read,'probe_capabilities',{'download_probe':False}) or {}
symbol = '601869.SH'
etf = '562590.SH'
codes = [symbol,etf]
dates = ['20261222','20261225']
for n in ('query_account_infos query_account_status query_stock_asset query_stock_positions '
          'query_stock_orders query_stock_trades query_execution_snapshot query_position_statistics '
          'query_new_purchase_limit query_ipo_data query_secu_account describe_trade_detail_fields').split():
    probe(n,getattr(trader,n),acc)
probe('query_stock_position',trader.query_stock_position,acc,symbol)
orders = values.get('query_stock_orders')
if orders and getattr(orders[0],'order_id',None):
    probe('query_stock_order',trader.query_stock_order,acc,orders[0].order_id)
for n in ('query_stock_asset query_stock_positions query_stock_orders query_stock_trades '
          'query_account_infos query_account_status query_ipo_data query_new_purchase_limit query_secu_account').split():
    def async_result():
        received = []
        getattr(trader,n+'_async')(acc,callback=received.append)
        for i in range(20):
            if received:
                return received[0]
            time.sleep(.05)
        raise TimeoutError('callback not received')
    probe(n+'_async',async_result)
probe('reload_status',trader.reload_status)
for n in ('get_market_data_ex','get_market_data','get_local_data'):
    opts = dict(heal=False,subscribe=False,use_formula=False,backfill_pre_close=False) if n=='get_market_data_ex' else {}
    probe(n,getattr(data,n),['close','volume'],codes,'1d',*dates,fill_data=False,**opts)
probe('legacy_count',data.get_market_data,['close','volume'],codes,'1d','','20261225',4,fill_data=False)
probe('minute',data.get_market_data_ex,['close','volume'],codes,'1m','20261228093000','20261228094500',
      heal=False,subscribe=False,use_formula=False,fill_data=False,backfill_pre_close=False)
for n in ('get_instrument get_instrument_detail get_instrumentdetail get_instrument_type get_stock_type '
          'get_stock_name get_open_date get_last_close get_last_volume get_total_share get_float_caps '
          'get_bvol get_svol get_trade_times get_turn_over_rate get_contract_multiplier get_his_st_data '
          'get_hkt_details get_hkt_statistics').split():
    probe(n,getattr(data,n),symbol)
probe('etf_detail',data.get_instrument_detail,etf)
probe('etf_last_close',data.get_last_close,etf)
probe('call_method',data.call_method,'get_last_close',stock=symbol)
for n in ('get_full_tick','get_ticks'):
    probe(n,getattr(data,n),codes)
probe('tick_repeat',data.get_full_tick,codes,market_fallback=False)
for n in ('get_markets get_sector_list get_holidays get_risk_free_rate get_deployment_info '
          'quote_subscription_status local_cache_stats get_etf_info').split():
    probe(n,getattr(data,n))
for n,args in {
    'is_stock_type':[symbol,'stock'],'get_factor_data':[['close'],[symbol],*dates],
    'get_date_location':['20261225'],'get_industry':['CSRC1采矿业'],
    'get_close_price':['SH','601869',int(datetime(2026,12,25,15).timestamp()*1000)],
    'get_top10_share_holder':[[symbol],'flow_holder','20260101','20261225'],
    'get_north_finance_change':['1d'],'get_cb_info':['113052.SH'],
    'get_stock_list_in_sector':['沪深300'],'get_sector_info':['沪深300'],
    'get_market_last_trade_date':['SH'],'get_trading_calendar':['SH',*dates],
    'get_trading_dates':['SH',*dates],'get_divid_factors':[symbol,'20260101','20261225'],
    'get_index_weight':['000300.SH'],'get_weight_in_index':['000300.SH','600519.SH'],
    'get_main_contract':['IF00.IF'],'get_contract_expire_date':['IF2701.IF'],
    'get_his_contract_list':['IF'],'get_his_index_data':['000300.SH'],
    'get_option_list':['510050.SH','202701','CALL'],'get_option_undl_data':['510050.SH'],
    'get_his_option_list':['510050.SH','202612'],'get_his_option_list_batch':['510050.SH',*dates],
    'get_ipo_info':dates,'get_turnover_rate':[symbol,*dates],
    'get_longhubang':[[symbol],*dates],'get_holder_num':[[symbol],'20260101','20261225'],
    'get_financial_data':[[symbol],['Balance'],'20260101','20261225'],
    'get_raw_financial_data':[['ASHAREBALANCESHEET.tot_assets'],[symbol],'20260101','20261225'],
    'get_l2_quote':[[],symbol,'20261228093100','20261228093200',3],
    'get_l2_order':[[],symbol,'20261228093100','20261228093200',3],
    'get_l2_transaction':[[],symbol,'20261228093100','20261228093200',3],
    'datetime_to_timetag':['20261225093000'],'timetag_to_datetime':[1798162200000,'%Y%m%d%H%M%S'],
    'timetagToDateTime':[1798162200000,'%Y%m%d%H%M%S'],
    'bsm_price':['C',100,100,.02,.2,30],'bsm_iv':['C',100,100,2.37,.02,30]
}.items():
    probe(n,getattr(data,n),*args)
options = values.get('get_option_list')
if isinstance(options,list) and options and isinstance(options[0],str):
    for n in ('get_option_detail_data','get_option_undl','get_option_iv'):
        probe(n,getattr(data,n),options[0])
    probe('get_option_detail_data_batch',data.get_option_detail_data_batch,options[:2])
probe('get_ETF_list',read,'get_ETF_list',{'market':'SH','stock_code':'562590'})
probe('get_hkt_exchange_rate',read,'get_hkt_exchange_rate')
probe('get_last_order_id',read,'get_last_order_id',{'detail_type':'ORDER'})
probe('get_history_trade_detail_data',read,'get_history_trade_detail_data',
      {'start_date':'20261225','end_date':'20261225','detail_type':'DEAL'})
probe('local_minute',data.get_local_data,['close','volume'],codes,'1m','20261228093000','20261228094500',fill_data=False)
probe('old_close',data.get_market_data_ex,['close','volume'],codes,'1d','20261211','20261211',
      heal=False,subscribe=False,use_formula=False,fill_data=False,backfill_pre_close=False)
for c in ['600519.SH','000001.SZ','510050.SH']:
    probe('detail_'+c,data.get_instrument_detail,c)
for c in ['000063.SZ','000300.SH',etf]:
    probe('type_'+c,data.get_stock_type,c)
probe('sector_local',data.get_sector_list,allow_local=True)
probe('sector_info_local',data.get_sector_info,'沪深300',allow_local=True)
probe('weight_local',data.get_index_weight,'000300.SH',allow_local=True)

# A nonempty response alone does not establish accuracy.
def check(name, ok, note):
    if name in results and results[name][0] not in ('调用异常','空值','冲突'):
        results[name][:2] = ['样本通过' if ok else '冲突',note]

def validate():
    day = datetime.strptime(ping['server_time'][:10],'%Y-%m-%d').strftime('%Y%m%d')
    for key,expected_type in [('get_stock_type','stock'),('type_000063.SZ','stock'),
                              ('type_000300.SH','index'),('type_'+etf,'etf')]:
        flags = values.get(key) or {}
        check(key,flags.get(expected_type) is True and not (flags.get('stock') and flags.get('index')),
              '兼容层分类标记 '+expected_type+'，排除股票与指数双重分类')
    check('is_stock_type',values.get('is_stock_type') is True,'长飞光纤 stock 标签')
    check('get_trade_times',values.get('get_trade_times')==[[33300,33900,2],[34200,41400,3],
          [46800,53820,3],[53820,54000,8]],'沪市主板交易时段，秒；允许读本机 quotetimeinfo')
    turnover = values.get('get_turn_over_rate')
    if isinstance(turnover,float):
        check('get_turn_over_rate',turnover>0,'按最新成交股数和流通股本推算，含单位检查，非原生；比例 '+str(turnover))
    if (values.get('quote_subscription_status') or {}).get('configured') is False:
        results['quote_subscription_status'][:2] = ['未配置','诊断接口正常返回，未开启全行情推送']
    sectors = values.get('sector_local') or []
    check('sector_local','沪深300' in sectors and len(sectors)==len(set(sectors)),
          f'本地快照 {len(sectors)} 个去重名称，非实时')
    info = values.get('sector_info_local')
    if hasattr(info,'columns'):
        check('sector_info_local',set(info.sector)=={'沪深300'} and '指数成分股板块' in set(info.category),
              '本地目录分类，非实时')
    weights = values.get('weight_local') or {}
    if weights:
        check('weight_local',len(weights)==300 and set(weights)==set(values.get('get_stock_list_in_sector') or [])
              and abs(sum(weights.values())-100)<.16 and weights.get('600519.SH')==values.get('get_weight_in_index'),
              '本机快照：成分集合、权重和及单股对照；不证明时效')
    expected = ['20261222','20261223','20261224','20261225']
    deployment = values.get('get_deployment_info') or {}
    check('get_deployment_info',all(deployment.get(k)==ping[k] for k in ('version','rpc_revision')),
          '版本和 RPC 修订号与 ping 对照')
    check('get_markets',{'SH','SZ'}.issubset(values.get('get_markets') or []),'沪深市场代码存在')
    check('get_industry',all(re.fullmatch(r'\d{6}\.(SH|SZ|BJ)',str(c)) for c in values.get('get_industry') or []),
          '行业样本代码格式检查，不验证成分完整性')
    for key in ['query_account_infos', 'query_account_status']:
        kind = acc.account_type if key=='query_account_infos' else ping['account_type']
        check(key,any(x.account_id==account and x.account_type==kind
                      for x in values.get(key) or []),'账户标识及类型对照，预期 '+str(kind))
    financial = values.get('get_financial_data')
    if hasattr(financial,'columns') and len(financial):
        fields = financial.drop(columns=['index','m_anntime','m_timetag'],errors='ignore')
        if not fields.notna().any().any():
            results['get_financial_data'][:2] = ['空值',f'Balance 共 {len(financial)} 行，{len(fields.columns)} 个财务字段全为空']
    if values.get('get_contract_expire_date') in ('0','00000000'):
        results['get_contract_expire_date'][:2] = ['空值','IF2701.IF 到期日返回零占位符']
    if values.get('get_main_contract') in ('IF00','IF00.IF'):
        results['get_main_contract'][:2] = ['待核','返回连续合约标识，无法确认具体交割月份']
    for key in ('get_hkt_statistics','get_north_finance_change'):
        stamps = [int(k) for k in values.get(key) or {} if str(k).isdigit() and len(str(k))==13]
        if stamps:
            latest = datetime.fromtimestamp(max(stamps)/1000).strftime('%Y%m%d')
            results[key][1] = '返回最新日期 '+latest+'，不验证资金数值'
            if latest < dates[-1]:
                results[key][0] = '待核'
    holidays = values.get('get_holidays') or []
    check('get_holidays',all(re.fullmatch(r'\d{8}',str(h)) for h in holidays)
          and not set(expected).intersection(holidays),'日期格式与本次四个交易日无冲突，仅核对样本')
    div = values.get('get_divid_factors')
    if hasattr(div,'columns') and 'dr' in div:
        check('get_divid_factors',div.index.is_unique and div.index.is_monotonic_increasing
              and all('20260101'<=str(x)<='20261225' for x in div.index)
              and (div.dr>0).all(),'除权因子日期有序、唯一、区间内且因子为正')
    cache = values.get('local_cache_stats')
    if isinstance(cache,tuple) and len(cache)==2:
        check('local_cache_stats',cache[0]>=0 and isinstance(cache[1],list),'缓存计数和周期列表格式')
    for key in ['query_secu_account','query_secu_account_async']:
        sec = values.get(key)
        if sec:
            check(key,sec.account_id==account and sec.total_asset>0 and sec.cash>=0,
                  '账户标识和资产取值检查')
    limits = values.get('query_new_purchase_limit') or {}
    check('query_new_purchase_limit',{'SH','SZ'}.issubset(limits) and all(isinstance(v,(int,float)) and v>=0 for v in limits.values()),
          '沪深额度字段及非负性')
    issues = values.get('query_ipo_data') or {}
    check('query_ipo_data',all(isinstance(v,dict) and str(v.get('purchaseDate'))==day
          and 0<v.get('minPurchaseNum',0)<=v.get('maxPurchaseNum',0) and v.get('issuePrice',0)>0
          for v in issues.values()),'申购日期、上下限和发行价范围')
    if orders:
        order_map = {str(o.order_sysid):o for o in orders}
        check('query_stock_orders',len(order_map)==len(orders) and all(
              o.account_id==account and o.order_sysid and 0<=o.traded_volume<=o.order_volume
              for o in orders),f'{len(orders)} 笔委托，核对账户、系统编号唯一性和数量')
        single = values.get('query_stock_order')
        if single:
            check('query_stock_order',all(getattr(single,k)==getattr(orders[0],k)
                  for k in ('order_sysid','stock_code','order_volume','order_type','order_id')),
                  '按委托编号查询与列表首笔的五项字段比对')
        fills = values.get('query_stock_trades')
        if fills:
            totals = Counter()
            consistent = True
            for fill in fills:
                oid = str(fill.order_sysid)
                order = order_map.get(oid)
                totals[oid] += fill.traded_volume
                consistent &= (order is not None and fill.account_id==account and fill.stock_code==order.stock_code
                               and fill.order_type==order.order_type and fill.traded_volume>0 and fill.traded_price>0
                               and abs(fill.traded_price*fill.traded_volume-fill.traded_amount)<.02)
            check('query_stock_trades',consistent and all(totals[k]==v.traded_volume for k,v in order_map.items()),
                  f'{len(fills)} 笔成交，核对方向、代码、金额和每笔委托累计成交量')
    for key in ('get_trading_dates','get_trading_calendar'):
        check(key,values.get(key)==expected,'核对 12/22 至 12/25 四个交易日')
    check('get_market_last_trade_date',str(values.get('get_market_last_trade_date'))==day,'与服务端当日比较')
    for key,want in [('datetime_to_timetag',1798162200000),('timetag_to_datetime','20261225093000'),
                     ('timetagToDateTime','20261225093000'),('get_stock_name','长飞光纤')]:
        check(key,values.get(key)==want,'预期 '+str(want))
    for key,want,eps in [('bsm_price',2.368335,.002),('bsm_iv',.20015,.001)]:
        if isinstance(values.get(key),(float,int)):
            check(key,abs(values[key]-want)<eps,'欧式看涨平值 30 天，实际 '+str(values[key]))
    sector = values.get('get_stock_list_in_sector')
    if sector:
        check('get_stock_list_in_sector',len(set(sector))==300 and '600519.SH' in sector,
              '沪深300去重数量 '+str(len(set(sector)))+'，检查600519.SH')
    legacy = (values.get('legacy_count') or {}).get('close')
    if legacy is not None and not legacy.empty:
        labels = list(map(str,legacy.columns))
        check('legacy_count',labels==expected,'截止12/25，count=4，返回 '+','.join(labels))
    one = values.get('minute') or {}
    two = values.get('local_minute') or {}
    labels = [f'2026122809{i}00' for i in range(30,46)]
    if all(c in one and c in two for c in codes):
        ok = all(list(map(str,one[c].index))==labels and list(map(str,two[c].index))==labels
                 and all((one[c][field]>0).all() and (one[c][field].values==two[c][field].values).all()
                         for field in ('close','volume')) for c in codes)
        for key in ('minute','local_minute'):
            check(key,ok,'两持仓 09:30–09:45 含首尾各16条，时间、正收盘价与正成交量逐行同源交叉核对')
    asset = values.get('query_stock_asset')
    if asset:
        check('query_stock_asset',asset.account_id==account and abs(asset.total_asset-asset.cash-asset.market_value-asset.frozen_cash)<.02,
              f'总资产减现金、持仓市值和冻结现金，差额 {asset.total_asset-asset.cash-asset.market_value-asset.frozen_cash:.2f} 元')
    holdings = values.get('query_stock_positions')
    if holdings:
        stats = values.get('query_position_statistics')
        if stats:
            check('query_position_statistics',
                  {p.stock_code:p.position for p in stats if p.position} ==
                  {p.stock_code:p.volume for p in holdings if p.volume},'非零仓位与持仓明细股数对照')
        check('query_stock_positions',all(0<=p.can_use_volume<=p.volume and abs(p.market_value-p.price*p.volume)<.02 for p in holdings),
              '可用量与市值检查，市值减单价乘数量差额 '+str({p.stock_code:round(p.market_value-p.price*p.volume,2) for p in holdings}))
        single = values.get('query_stock_position')
        if single:
            check('query_stock_position',any(p.stock_code==single.stock_code==symbol and p.volume==single.volume for p in holdings),
                  '单只查询与持仓列表股数一致性')
    snap = values.get('query_execution_snapshot')
    if snap and isinstance(snap,dict):
        for key,field in [('query_stock_orders','orders'),('query_stock_trades','trades')]:
            if values.get(key)==[] and snap.get(field)==[]:
                results[key][:2] = ['空表一致','与执行快照同为空，不证明有订单时的字段正确']
        check('query_execution_snapshot',str(snap.get('account_id'))==account and all(isinstance(snap.get(k),list) for k in ['orders','trades']),
              '核对账户及委托、成交列表结构')
    for key,v in values.items():
        if key.endswith('_async') and key[:-6] in values:
            other = values[key[:-6]]
            if isinstance(v,(dict,list)) and isinstance(other,type(v)):
                check(key,len(v)==len(other),'收到回调，核对同步结果类型、条数，不验证并发')
            elif key=='query_stock_asset_async' and v and other:
                check(key,v.account_id==other.account_id and v.cash==other.cash,'回调账户与现金核对')
    daily = values.get('get_market_data_ex') or {}
    local = values.get('get_local_data') or {}
    old = values.get('get_market_data') or {}
    if old and all(c in daily for c in codes):
        check('get_market_data',all(k in old and list(map(str,old[k].columns))==expected
              and all(c in old[k].index and list(old[k].loc[c])==list(daily[c][k]) for c in codes)
              for k in ['close','volume']),'旧版日线与扩展接口逐项核对日期、收盘、成交量')
    if symbol in daily and not daily[symbol].empty:
        for name in ['get_close_price','call_method']:
            if name=='call_method' and day!='20261228':
                continue
            v = values.get(name)
            if isinstance(v,(int,float)):
                check(name,abs(v-daily[symbol].close.iloc[-1])<1e-6,'核对 12/25 收盘价')
    if all(c in daily and c in local for c in codes):
        ok = all(list(map(str,daily[c].index))==expected and list(map(str,local[c].index))==expected
                 and all((daily[c][k]>0).all() and (daily[c][k].values==local[c][k].values).all()
                         for k in ['close','volume']) for c in codes)
        for key in ('get_market_data_ex','get_local_data'):
            check(key,ok,'两标的连续四日日线日期、收盘、成交量交叉核对，同源')
    ref = values.get('get_instrument_detail') or {}
    if ref.get('VolumeMultiple'):
        check('get_contract_multiplier',values.get('get_contract_multiplier')==ref['VolumeMultiple'],
              '与合约详情的 VolumeMultiple 对照')
    for key,field in [('get_last_volume','FloatVolume'),('get_float_caps','FloatVolume'),('get_total_share','TotalVolume'),('get_open_date','OpenDate')]:
        if ref.get(field):
            check(key,str(values.get(key))==str(ref[field]),'仅核对与合约表 '+field+' 一致，未验证时效')
    typ = values.get('get_instrument_type') or {}
    check('get_instrument_type',typ.get('stock') is True and typ.get('etf') is False,'检查601869为股票')
    for key in ['get_instrument','get_instrument_detail','get_instrumentdetail','etf_detail']+[k for k in values if k.startswith('detail_')]:
        d = values.get(key) or {}
        code = key[7:] if key.startswith('detail_') else etf if key=='etf_detail' else symbol
        check(key,str(d.get('TradingDay'))==day and d.get('InstrumentID')==code.split('.')[0] and valid_limits(d),
              code+' 合约日期='+str(d.get('TradingDay'))+' 服务日期='+day+'，核对代码、限价顺序和步长')
    for c, key in zip(codes,['get_last_close','etf_last_close']):
        if c in daily and not daily[c].empty and day=='20261228':
            prev = round(float(daily[c]['close'].iloc[-1]),4)
            raw = values.get(key)
            if isinstance(raw,(float,int)):
                check(key,abs(raw-prev)<1e-5,f'{c} 返回 {raw}，12/25 收盘 {prev}')
    for key in ['get_full_tick','get_ticks','tick_repeat']:
        ticks = values.get(key) or {}
        if not ticks:
            continue
        notes = []
        ok = True
        for c in codes:
            tick = ticks.get(c,{})
            d = values.get('etf_detail' if c==etf else 'get_instrument_detail') or {}
            stamp = tick.get('timetag','')
            price = tick.get('lastPrice',0)
            inside = d.get('DownStopPrice',0)<=price<=d.get('UpStopPrice',0)
            try:
                lag = (sampled_at[key]-datetime.strptime(stamp,'%Y%m%d %H:%M:%S')).total_seconds()
            except (ValueError, TypeError):
                lag = float('inf')
            same = abs(float(tick.get('lastClose') or 0)-float(d.get('PreClose') or 0))<1e-6
            ok &= (stamp[:8]==day and -5<=lag<=60 and price>0 and inside and same
                   and valid_limits(d) and str(d.get('TradingDay'))==day)
            notes.append(f"{c} {stamp} 价{price:.3f} 延迟{lag:.1f}s lastClose={tick.get('lastClose')} 与合约相符={same} 合约区间内={inside}")
        check(key,ok,' | '.join(notes))
    if values.get('old_close'):
        results['old_close'][1] = '12/11 '+str({c:round(float(f.close.iloc[-1]),4) for c,f in values['old_close'].items() if not f.empty})

validate()

def save(file,columns,records):
    with (OUT/file).open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(records)

def skipped(n):
    if re.search('submit|cancel|passorder|order_stock|appointment_async|smt_appointment|transfer|subscribe|convert_bond|sell_back|ipo_subscribe|download|reload|sync_|create_|sector_folder|remove_|reset_|add_|stop|start|connect|register|run|set_|gen_factor',n):
        return '不触发交易、订阅、下载或状态变更'
    if re.search('credit|smt|compact|debt|assure|short_contract|appointment',n):
        return '非信用账户或缺业务前提'
    if 'option' in n:
        return '缺有效期权合约样本'
    if 'order' in n or 'request' in n or 'formula' in n:
        return '缺有效业务ID或公式上下文'
    return '未构造安全样本'

def inventory():
    items = []
    for layer,obj in [('Data',data),('Trader',trader)]:
        for name,fn in inspect.getmembers(type(obj),inspect.isfunction):
            if name.startswith('_'):
                continue
            status = results[name][0] if name in results else '未调用'
            note = results[name][1] if name in results else skipped(name)
            items.append([layer,name,str(inspect.signature(fn)),status,note])
    save('bridge.csv',['层','方法','签名','结论','说明'],items)
    save('probes.csv',['用例','结论','证据或错误','耗时ms','调用路由'],
         [[n,*result,' '.join(sorted(routes.get(n,[])))] for n,result in results.items()])
    names = rpc.READ_METHODS | rpc.ORDER_METHODS | set(rpc.METHOD_ALIASES)
    rpc_rows = []
    for name in sorted(names):
        target = rpc.METHOD_ALIASES.get(name,name)
        tests = [k for k,v in routes.items() if target in v]
        rpc_rows.append([name,target,','.join(tests),'' if tests else skipped(name)])
    save('rpc.csv',['RPC名称','规范路由','相关用例（含异常，不证明别名独立可用）','未测原因'],rpc_rows)
    bindings = []
    for kind in ('qmt_globals','contextinfo_methods'):
        for name,found in caps.get(kind,{}).items():
            bindings.append([kind,name,found])
    save('bindings.csv',['层','名称','服务端可调用（不代表结果正确）'],bindings)
    docs = {}
    page = '?'
    for line in (ROOT/'.agents/skills/QMT-expert/references/md/python/python_api.md').read_text(encoding='utf-8').splitlines():
        marker = re.search(r'<!-- page (\d+)',line)
        if marker:
            page = marker[1]
        match = re.search(r'用法[:：]\s*(?:[\w, ]+?=\s*)?((?:ContextInfo\.)?[a-zA-Z_]\w*)\s*\(',line)
        if match:
            docs.setdefault(match[1],page)
    for layer,name,found in bindings:
        docs.setdefault(('ContextInfo.' if layer=='contextinfo_methods' else '')+name,'探针补充')
    doc_rows = []
    for name,page in sorted(docs.items()):
        kind = 'contextinfo_methods' if '.' in name else 'qmt_globals'
        doc_rows.append([name,page,caps.get(kind,{}).get(name.split('.')[-1],'未探测')])
    save('documented.csv',['Python API 用法或服务端绑定','页码','绑定状态'],doc_rows)
    native = []
    if NATIVE:
        for file in sorted(Path(NATIVE.origin).parent.rglob('*.py')):
            module = file.relative_to(Path(NATIVE.origin).parent)
            tree = ast.parse(file.read_bytes(),filename=str(file))
            for parent in [tree]+[n for n in tree.body if isinstance(n,ast.ClassDef) and not n.name.startswith('_')]:
                for fn in parent.body:
                    if isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) and not fn.name.startswith('_'):
                        native.append([str(module),getattr(parent,'name',''),fn.name,fn.lineno,'静态定义，未连接原生服务'])
    save('native.csv',['模块','类','公开方法','行','范围'],native)
    report = [
        '# 本机 QMT 接口审计',
        f'{start:%F %T} 至 {datetime.now():%T}，上海时间。大 QMT Pipe {ping["version"]}，普通股票账户。',
        f'兼容层 {len(items)} 个公开方法，按方法统计 {dict(Counter(i[3] for i in items))}。',
        f'共 {len(results)} 个用例（含不同标的、周期和底层 RPC），按用例统计 {dict(Counter(i[0] for i in results.values()))}。',
        f'规范 RPC {len(rpc.READ_METHODS|rpc.ORDER_METHODS)} 个，别名 {len(rpc.METHOD_ALIASES)} 个。服务端绑定探测 {len(bindings)} 个，其中 {sum(i[2] for i in bindings)} 个可调用。',
        f'文档用法和探针名称 {len(docs)} 个。原生 SDK 的 Python 源码公开函数和方法 {len(native)} 个。各层有重名，不可相加。',
        '## 判断范围',
        '样本通过只代表所列断言。部分比较来自同一终端，不能独立确认交易所真值。有返回只确认响应，空值并不代表故障。冲突表示不同字段或来源不一致，不能据此断定整条接口失效。',
        '不使用 Redis、外部行情、下单、撤单、订阅管理、下载或部署变更。未启动原生 MiniQMT。未验证回测专用上下文、客户端内部 C++ 实现或真实成交链路。',
        'bridge.csv 列出兼容层，probes.csv 逐项给出证据，rpc.csv 是路由覆盖，bindings.csv 是服务端探针，documented.csv 从用法行提取，native.csv 仅为静态定义。',
        '历史输入固定为 2026-12-22 至 25 的日线、12-11 收盘和 12-28 09:30 至 09:45 分钟线。重跑命令 `python tools/qmt_read_audit.py`，会更新本目录。',
        '## 关键用例',
    ]
    for key in ['get_full_tick','tick_repeat','get_instrument_detail','etf_detail','get_last_close','etf_last_close','old_close','get_market_data_ex','get_local_data','get_market_data','legacy_count','minute','local_minute','query_stock_asset','query_stock_positions','query_stock_orders','query_stock_trades','get_financial_data','get_hkt_statistics','get_main_contract','get_contract_expire_date']:
        if key in results:
            report.append('- '+key+'　'+'　'.join(results[key][:2]))
    report.append('## 注意事项')
    report.append('盘中资产和持仓各字段可能异步刷新，单次差额不证明资产损失。检查原始响应也发现同类偏差，做决策前须重新对账。日线和分钟线按用例分别判断，早先空返回不等于整个时段不可用。')
    report.append('原生接口参照 [XtData](https://dict.thinktrader.net/nativeApi/xtdata.html) 与 [XtTrader](https://dict.thinktrader.net/nativeApi/xttrader.html)。大 QMT 参考项目 Python API 第 56–57、66–67 页。')
    (OUT/'README.md').write_text('\n\n'.join(report)+'\n',encoding='utf8')
    print('\n'.join(report[2:6]))

inventory()
