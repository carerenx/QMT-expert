"""Local, read-only QMT reference data. No SDK connection or cache writes."""
import datetime
import math
from pathlib import Path
import warnings


def data_dir(api):
    if api.client.transport_name != 'pipe':
        raise NotImplementedError('Local metadata requires the local Pipe bridge')
    root = Path(api.get_deployment_info().get('qmt_python_dir') or '')
    if not root.is_absolute() or root.drive.startswith('\\\\') or not (root / 'datadir').is_dir():
        raise FileNotFoundError('No local QMT datadir for this Pipe endpoint')
    return root / 'datadir'


def source_note(path):
    stamp = datetime.date.fromtimestamp(path.stat().st_mtime)
    warnings.warn('QMT local snapshot {} (file date {}, freshness unverified)'.format(
        path.name, stamp), RuntimeWarning, stacklevel=3)


def sectors(api, name=''):
    root = data_dir(api) / 'Sector'
    source_note(root)
    rows = sorted((entry.name, entry.parent.name) for entry in root.glob('*/*')
                  if (not name or entry.name == name) and entry.name != 'sectorConfig.xml'
                  and entry.is_file() and entry.stat().st_size > 0)
    if not rows:
        raise LookupError('No matching local sector files')
    return rows


def weights(api, code):
    path = data_dir(api) / 'Weight' / 'sectorWeightData.txt'
    number, exchange = code.upper().split('.')
    marker = exchange + number + ';'
    with path.open(encoding='utf-8-sig') as stream:
        line = next((row for row in stream if row.startswith(marker)), None)
    if not line:
        raise LookupError('No local weights for ' + code)
    pairs = [pair.split(',') for pair in line.strip().rstrip(';').split(';')[1:]]
    result = {stock: float(value) for stock, value in pairs}
    tolerance = len(pairs) * .0005 + 1e-6
    if (len(result) != len(pairs) or abs(sum(result.values()) - 100) > tolerance
            or not all(math.isfinite(v) and 0 < v <= 100 for v in result.values())):
        raise ValueError('Invalid local index weight snapshot')
    source_note(path)
    return result


def decode_schedule(blob):
    # The bridge shadows the installed xtquant package. Load only its BSON codec.
    from importlib import metadata, util
    import sys
    name = '_qmt_time_bson'
    if name not in sys.modules:
        path = metadata.distribution('xtquant').locate_file('xtquant/xtbson/__init__.py')
        spec = util.spec_from_file_location(name, path)
        module = util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name].BSON.decode(blob)['content'].values()


def trade_times(api, code):
    # Restrict the default market schedule to ordinary mainland main-board stocks.
    number, market = code.upper().split('.')
    prefixes = {'SH': ('600', '601', '603', '605'), 'SZ': ('000', '001', '002', '003')}
    if (len(number) != 6 or not number.isdigit() or not number.startswith(prefixes.get(market, ()))
            or not api.get_instrument_type(code).get('stock')):
        raise NotImplementedError('No verified default stock schedule for ' + code)
    path = data_dir(api) / 'quotetimeinfo'
    rows = decode_schedule(path.read_bytes())
    schedule = [r['7'] for r in rows if r['M'] == market and r['0'] == '*']
    if len(schedule) != 1:
        raise ValueError('Missing or ambiguous default time table')

    def seconds(text):
        stamp = datetime.datetime.strptime(text, '%H%M%S')
        return stamp.hour * 3600 + stamp.minute * 60 + stamp.second

    result = []
    for item in schedule[0].split('|'):
        interval, kind, _ = item.split(':')
        start, end = map(seconds, interval.split('-'))
        if start >= end or (result and start < result[-1][1]) or kind not in ('2', '3', '8'):
            raise ValueError('Invalid default stock trading period')
        result.append([start, end, int(kind)])
    source_note(path)
    return result
