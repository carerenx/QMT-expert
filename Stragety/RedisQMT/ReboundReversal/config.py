"""Account shared with the project Pipe client."""
from pathlib import Path

_lines = (Path(__file__).resolve().parents[3] / 'trading_account.txt').read_text(encoding='utf-8-sig').splitlines()
_accounts = [line.split('#', 1)[0].strip() for line in _lines]
_accounts = [value for value in _accounts if value]
if len(_accounts) != 1 or not _accounts[0].isascii() or not _accounts[0].isdigit():
    raise ValueError('trading_account.txt must contain exactly one uncommented numeric account ID')
ACCOUNT = _accounts[0]
