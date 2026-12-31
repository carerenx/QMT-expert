import hashlib
import json

import pytest

from Stragety.ArchiveRotation.collect_earnings_forecast_pilot import collect, qualifies


@pytest.mark.parametrize('code,title,expected', [
    ('600001', '关于2021年第一季度业绩预增公告', True),
    ('000001', '2021年度第一季度业绩预告', True),
    ('002001', '2021年第一季度业绩预告修正公告', True),
    ('300001', '2021年第一季度业绩预告', False),
    ('600001', '2020年第一季度业绩预增公告', False),
    ('600001', '2021年年度业绩预告', False),
    ('600001', '2021年第一季度业绩预告说明会通知', False),
])
def test_forecast_pilot_fixes_period_and_board_without_discarding_corrections(code, title, expected):
    assert qualifies(code, title) is expected


def test_inconsistent_query_page_is_recorded_before_collection_stops(tmp_path, monkeypatch):
    payloads = [dict(totalAnnouncement=31, announcements=[dict(
        secCode='600001', announcementTitle='2020年度业绩预告', adjunctUrl=f'finalpage/2021-04-15/{number}.PDF')
        for number in range(30)]), dict(totalAnnouncement=0, announcements=None)]

    class Response:
        def __init__(self, data):
            self.data = data
            self.content = json.dumps(data).encode('utf-8')

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    monkeypatch.setattr('Stragety.ArchiveRotation.collect_earnings_forecast_pilot.requests.post',
                        lambda *args, **kwargs: Response(payloads.pop(0)))
    with pytest.raises(ValueError, match='population changed'):
        collect(tmp_path, ['sh_forecast'])
    manifest = json.loads((tmp_path / 'collection_manifest.json').read_text(encoding='utf-8'))
    assert manifest['status'] == 'incomplete'
    assert len(manifest['queries']) == 2
    failure_page = manifest['queries'][1]
    assert failure_page['total'] == 0
    assert failure_page['expected_population'] == 31
    assert failure_page['sha256'] == hashlib.sha256((tmp_path / failure_page['file']).read_bytes()).hexdigest()
