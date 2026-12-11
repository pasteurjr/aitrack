from datetime import datetime, timedelta

import pytest

from server import dirijabem_geofence_ingestor as ingestor
from server.dirijabem_geofence_ingestor import rewind_start


def test_rewind_keeps_overlap_for_out_of_order_commits():
    assert rewind_start(20_000, window=10_000) == 10_000
    assert rewind_start(500, window=10_000) == 0


class FakeCursor:
    def __init__(self, attempts=1):
        self.attempts = attempts
        self.one = None
        self.many = []
        self.statements = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split())
        self.statements.append((normalized, params))
        if 'SELECT last_external_id' in normalized:
            self.one = {'last_external_id': 100}
        elif 'SELECT l.LOCDADCOD AS position_id' in normalized:
            self.many = [
                {
                    'position_id': 101, 'observed_at': datetime(2026, 1, 1),
                    'longitude': -46.6, 'latitude': -23.5,
                    'user_id': 1, 'plate': 'TESTE',
                    'recent_sample': False, 'speed_kmh': None,
                },
                {
                    'position_id': 102, 'observed_at': datetime(2026, 1, 1),
                    'longitude': -46.6, 'latitude': -23.5,
                    'user_id': 1, 'plate': 'TESTE',
                    'recent_sample': False, 'speed_kmh': None,
                },
            ]
        elif 'SELECT attempts FROM monitoramento.source_ingestion_failures' in normalized:
            self.one = {'attempts': self.attempts}

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many

    def close(self):
        pass


class FakeConnection:
    def __init__(self, attempts=1):
        self.cursor_instance = FakeCursor(attempts)
        self.commits = 0

    def cursor(self, dictionary=False):
        return self.cursor_instance

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


def test_poll_continues_after_bad_row_and_advances_watermark(monkeypatch):
    connection = FakeConnection(attempts=1)
    evaluated = []

    def evaluate(**kwargs):
        evaluated.append(kwargs['external_position_id'])
        if kwargs['external_position_id'] == 101:
            raise ValueError('posição inválida')

    monkeypatch.setattr(ingestor, 'get_connection', lambda: connection)
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position', evaluate)

    assert ingestor.poll_once() == 2
    assert evaluated == [101, 102]
    statements = [sql for sql, _params in connection.cursor_instance.statements]
    assert any('source_ingestion_failures' in sql for sql in statements)
    assert any('SET last_external_id = %s' in sql for sql in statements)


def test_poll_quarantines_after_retry_limit(monkeypatch):
    connection = FakeConnection(attempts=ingestor.MAX_FAILURE_ATTEMPTS)
    monkeypatch.setattr(ingestor, 'get_connection', lambda: connection)
    monkeypatch.setattr(
        ingestor,
        'evaluate_dirijabem_position',
        lambda **_kwargs: (_ for _ in ()).throw(ValueError('permanente')),
    )

    assert ingestor.poll_once() == 2
    statements = [sql for sql, _params in connection.cursor_instance.statements]
    assert any("SET status = 'quarantined'" in sql for sql in statements)
    assert any('source_position_receipts' in sql for sql in statements)


@pytest.mark.parametrize(('previous', 'current', 'seconds', 'recent', 'expected'), [
    (60, 25, 2, True, 'harsh_brake'),
    (25, 45, 2, True, 'harsh_accel'),
    (60, 57, 1, True, None),
    (60, 25, 0, True, None),
    (60, 25, 11, True, None),
    (60, 25, 2, False, None),
    (None, 25, 2, True, None),
    (float('nan'), 25, 2, True, None),
])
def test_dirijabem_velocity_delta_respects_elapsed_time_and_skips_noise(
    previous, current, seconds, recent, expected,
):
    now = datetime(2026, 12, 10, 12)
    result = ingestor._behavior_event({
        'recent_sample': recent, 'observed_at': now, 'speed_kmh': current,
        'previous_at': now - timedelta(seconds=seconds), 'previous_speed_kmh': previous,
        'position_id': 10, 'trip_id': 5, 'user_id': 50, 'plate': 'SIMD99',
        'longitude': -46.63, 'latitude': -23.55,
    })
    if expected is None:
        assert result is None
    else:
        assert result['type'] == expected
        assert result['episode_id'] == f'dirijabem:10:{expected}'
        assert result['source_record_id'] == 10


@pytest.mark.parametrize(('last_speed', 'expected'), [(85, False), (70, True), (None, True)])
def test_dirijabem_speed_uses_trip_history_to_rearm_outside_hysteresis(last_speed, expected):
    now = datetime(2026, 12, 11, 17)
    cursor = FakeCursor()
    cursor.one = {'speed_kmh': last_speed} if last_speed is not None else None
    row = {
        'recent_sample': True, 'speed_kmh': 85, 'previous_speed_kmh': 79,
        'observed_at': now, 'previous_at': now - timedelta(seconds=2),
        'position_id': 9, 'trip_id': 5, 'longitude': -46.63, 'latitude': -23.55,
        'user_id': 7, 'plate': 'SIMD7',
    }
    rule = {'speed_limit': 80, 'speed_limit_policy_id': 1, 'speed_limit_policy_version': 1}
    assert bool(ingestor._speeding_event(cursor, row, rule)) is expected
    assert ingestor._speeding_event(cursor, row, None) is None
