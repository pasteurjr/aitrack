from datetime import datetime, timedelta

import pytest

from server import dirijabem_geofence_ingestor as ingestor
from server.dirijabem_geofence_ingestor import IngestorState


def _position(position_id, trip_id=5, **fields):
    return {
        'position_id': position_id, 'observed_at': datetime(2026, 1, 1),
        'longitude': -46.6, 'latitude': -23.5, 'has_coords': 1,
        'user_id': 1, 'plate': 'TESTE', 'trip_id': trip_id,
        'recent_sample': False, 'historical_sample': False, 'speed_kmh': None,
        'direction_variation': None, **fields,
    }


class FakeCursor:
    def __init__(self, attempts=1, fresh=None, by_id=None, receipts=(), retry=()):
        self.attempts = attempts
        self.fresh = [_position(101), _position(102)] if fresh is None else fresh
        self.by_id = by_id or {}
        self.receipts = set(receipts)
        self.retry = list(retry)
        self.one = None
        self.many = []
        self.statements = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split())
        self.statements.append((normalized, params))
        self.many = []
        if 'SELECT last_external_id' in normalized:
            self.one = {'last_external_id': 100}
        elif 'SELECT l.LOCDADCOD AS position_id' in normalized:
            if 'IN (' in normalized:
                self.many = [self.by_id[i] for i in params if i in self.by_id]
            elif 'LOCDADCOD <= %s' in normalized:
                self.many = []
            else:
                self.many = self.fresh
        elif 'SELECT external_position_id FROM monitoramento.source_position_receipts' in normalized:
            self.many = [{'external_position_id': i} for i in params[1:] if int(i) in self.receipts]
        elif 'status = \'retry\'' in normalized:
            self.many = [{'external_position_id': str(i)} for i in self.retry]
        elif 'FROM dirijabem.localizacaodados WHERE CODVIA' in normalized:
            self.many = []
        elif 'SELECT attempts FROM monitoramento.source_ingestion_failures' in normalized:
            self.one = {'attempts': self.attempts}

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many

    def close(self):
        pass


class FakeConnection:
    def __init__(self, attempts=1, **cursor_options):
        self.cursor_instance = FakeCursor(attempts, **cursor_options)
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


def _statements(connection):
    return [sql for sql, _params in connection.cursor_instance.statements]


def test_poll_reads_by_primary_key_cursor_without_rewind_or_regexp(monkeypatch):
    connection = FakeConnection()
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position', lambda **_kwargs: [])

    assert ingestor.poll_once(connection, IngestorState()) == 2
    statements = _statements(connection)
    fresh = [sql for sql in statements if 'ORDER BY l.LOCDADCOD LIMIT' in sql]
    assert len(fresh) == 1 and 'WHERE l.LOCDADCOD > %s' in fresh[0]
    assert not any('REGEXP' in sql or 'CAST(' in sql for sql in statements)
    # Nenhuma subconsulta correlacionada para os pontos anteriores.
    assert not any('SELECT prior.LOCDADCOD' in sql for sql in statements)
    offset_update = next(params for sql, params in connection.cursor_instance.statements
                         if 'SET last_external_id' in sql)
    assert offset_update[0] == 102


def test_receipted_and_coordinate_less_positions_are_not_processed(monkeypatch):
    connection = FakeConnection(fresh=[
        _position(101), _position(102, has_coords=0), _position(103, user_id=None),
        _position(104),
    ], receipts={104})
    evaluated = []
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position',
                        lambda **kwargs: evaluated.append(kwargs['external_position_id']))

    assert ingestor.poll_once(connection, IngestorState()) == 1
    assert evaluated == [101]


def test_id_gap_is_rechecked_by_id_and_expires(monkeypatch):
    state = IngestorState()
    late = _position(102)
    connection = FakeConnection(fresh=[_position(101), _position(103)], by_id={102: late})
    evaluated = []
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position',
                        lambda **kwargs: evaluated.append(kwargs['external_position_id']))
    clock = [1000.0]
    monkeypatch.setattr(ingestor.time, 'monotonic', lambda: clock[0])

    # O ID 102 ainda não estava visível: vira buraco rastreado.
    connection.cursor_instance.by_id = {}
    assert ingestor.poll_once(connection, state) == 2
    assert sorted(state.gaps) == [102]

    # O commit atrasado aparece: é lido só pelo ID e processado uma vez.
    connection.cursor_instance.fresh = []
    connection.cursor_instance.by_id = {102: late}
    assert ingestor.poll_once(connection, state) == 1
    assert evaluated == [101, 103, 102]
    assert state.gaps == {}

    # Buraco que nunca aparece (rollback) expira após a janela.
    state.track_gaps(110, clock[0])
    assert sorted(state.gaps) == list(range(104, 110))
    clock[0] += ingestor.GAP_WINDOW_SECONDS + 1
    assert state.open_gaps(clock[0]) == []


def test_failed_position_is_retried_by_id(monkeypatch):
    connection = FakeConnection(fresh=[], by_id={90: _position(90)}, retry=[90])
    evaluated = []
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position',
                        lambda **kwargs: evaluated.append(kwargs['external_position_id']))

    state = IngestorState()
    state.started = True
    assert ingestor.poll_once(connection, state) == 1
    assert evaluated == [90]


def test_previous_points_come_from_memory_after_first_lookup(monkeypatch):
    state = IngestorState()
    connection = FakeConnection(fresh=[
        _position(201, speed_kmh=40, direction_variation=1.0),
        _position(202, speed_kmh=50, direction_variation=2.0),
        _position(203, speed_kmh=60, direction_variation=3.0),
    ])
    seen = []
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position', lambda **_kwargs: [])
    original = ingestor._process_row

    def capture(conn, cursor, row, simulated):
        seen.append((row['position_id'], row['previous_speed_kmh'],
                     row['previous_direction_variation'], row['previous_previous_at']))
        return original(conn, cursor, row, simulated)
    monkeypatch.setattr(ingestor, '_process_row', capture)

    assert ingestor.poll_once(connection, state) == 3
    lookups = [sql for sql in _statements(connection) if 'WHERE CODVIA = %s' in sql]
    assert len(lookups) == 1
    assert [item[:3] for item in seen] == [(201, None, None), (202, 40, 1.0), (203, 50, 2.0)]
    assert seen[2][3] == datetime(2026, 1, 1)


def test_run_forever_backs_off_when_idle(monkeypatch):
    sleeps = []

    class Stop(Exception):
        pass

    class Connection(FakeConnection):
        def is_connected(self):
            return True
    connection = Connection(fresh=[])
    monkeypatch.setattr(ingestor, 'get_connection', lambda: connection)
    monkeypatch.setattr(ingestor, 'purge_receipts', lambda _conn: 0)

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 6:
            raise Stop
    monkeypatch.setattr(ingestor.time, 'sleep', sleep)
    with pytest.raises(Stop):
        ingestor.run_forever()
    assert sleeps[0] == min(ingestor.MAX_IDLE_SECONDS, ingestor.POLL_SECONDS * 2)
    assert sleeps == sorted(sleeps) and sleeps[-1] == ingestor.MAX_IDLE_SECONDS


@pytest.mark.parametrize(('previous', 'current', 'seconds', 'expected'), [
    (60, 25, 2, 'harsh_brake'),
    (25, 45, 2, 'harsh_accel'),
    (60, 57, 1, None),
    (60, 25, 0, None),
    (60, 25, 11, None),
    (None, 25, 2, None),
    (float('nan'), 25, 2, None),
])
def test_dirijabem_velocity_delta_respects_elapsed_time_and_skips_noise(
    previous, current, seconds, expected,
):
    now = datetime(2026, 12, 10, 12)
    result = ingestor._behavior_event({
        'observed_at': now, 'speed_kmh': current,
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
