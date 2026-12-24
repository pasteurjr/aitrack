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
        elif 'SELECT LOCDADCOD AS scan_id' in normalized:
            self.many = [{'scan_id':101},{'scan_id':102}]
        elif 'SELECT external_position_id FROM monitoramento.source_position_receipts' in normalized:
            self.many = []
        elif 'SELECT l.LOCDADCOD AS position_id' in normalized:
            self.many = [
                {
                    'position_id': 101, 'observed_at': datetime(2026, 1, 1),
                    'longitude': -46.6, 'latitude': -23.5,
                    'user_id': 1, 'plate': 'TESTE',
                    'recent_sample': False, 'historical_sample': False, 'speed_kmh': None,
                },
                {
                    'position_id': 102, 'observed_at': datetime(2026, 1, 1),
                    'longitude': -46.6, 'latitude': -23.5,
                    'user_id': 1, 'plate': 'TESTE',
                    'recent_sample': False, 'historical_sample': False, 'speed_kmh': None,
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


def test_receipted_page_advances_cursor_without_loading_context(monkeypatch):
    conn = FakeConnection()
    base = conn.cursor_instance.execute
    def execute(sql, params=()):
        base(sql, params)
        if 'SELECT external_position_id FROM monitoramento.source_position_receipts' in sql:
            conn.cursor_instance.many = [{'external_position_id':'101'}, {'external_position_id':'102'}]
    monkeypatch.setattr(conn.cursor_instance,'execute',execute)
    monkeypatch.setattr(ingestor,'get_connection',lambda:conn)
    assert ingestor.poll_once()==0
    statements=conn.cursor_instance.statements
    assert not any('SELECT l.LOCDADCOD AS position_id' in query for query,_ in statements)
    assert any('SET last_external_id' in query and params[0]==102 for query,params in statements)


def test_idle_replay_is_bounded_and_scheduled(monkeypatch):
    conn=FakeConnection()
    base=conn.cursor_instance.execute
    scans=[]
    def execute(sql,params=()):
        base(sql,params)
        if 'SELECT LOCDADCOD AS scan_id' in sql:
            scans.append(params)
            conn.cursor_instance.many=[]
        elif 'SELECT external_position_id FROM monitoramento.source_ingestion_failures' in sql:
            conn.cursor_instance.many=[]
    monkeypatch.setattr(conn.cursor_instance,'execute',execute)
    monkeypatch.setattr(ingestor,'get_connection',lambda:conn)
    monkeypatch.setattr(ingestor.time,'monotonic',lambda:100.)
    state=ingestor.ReplayState()
    assert ingestor.poll_once(state)==0
    assert scans==[(100,ingestor.BATCH_SIZE),(0,100,ingestor.BATCH_SIZE)]
    assert state.cursor is None and state.next_at==100.+ingestor.REPLAY_SECONDS
    scans.clear()
    assert ingestor.poll_once(state)==0
    assert scans==[(100,ingestor.BATCH_SIZE)]


def test_run_loop_waits_after_empty_and_full_batches(monkeypatch):
    calls=[]
    class StopLoop(Exception):pass
    monkeypatch.setattr(ingestor,'poll_once',lambda state: 0)
    def sleep(seconds):
        calls.append(seconds)
        raise StopLoop()
    monkeypatch.setattr(ingestor.time,'sleep',sleep)
    with pytest.raises(StopLoop):ingestor.run_forever()
    assert calls==[ingestor.IDLE_SECONDS]
    monkeypatch.setattr(ingestor,'poll_once',lambda state:ingestor.BATCH_SIZE)
    with pytest.raises(StopLoop):ingestor.run_forever()
    assert calls[-1]==ingestor.POLL_SECONDS


def test_retry_below_watermark_does_not_move_it_backwards(monkeypatch):
    conn = FakeConnection()
    base = conn.cursor_instance.execute
    evaluated = []

    def execute(sql, params=()):
        base(sql, params)
        if 'SELECT LOCDADCOD AS scan_id' in sql:
            conn.cursor_instance.many = []
        elif 'SELECT external_position_id FROM monitoramento.source_ingestion_failures' in sql:
            conn.cursor_instance.many = [{'external_position_id': '90'}]
        elif 'SELECT l.LOCDADCOD AS position_id' in sql:
            row = conn.cursor_instance.many[0]
            row['position_id'] = 90
            conn.cursor_instance.many = [row]

    monkeypatch.setattr(conn.cursor_instance, 'execute', execute)
    monkeypatch.setattr(ingestor, 'get_connection', lambda: conn)
    monkeypatch.setattr(ingestor, 'evaluate_dirijabem_position',
                        lambda **kwargs: evaluated.append(kwargs['external_position_id']))
    assert ingestor.poll_once() == 1
    assert evaluated == [90]
    assert not any('SET last_external_id' in sql for sql, _ in conn.cursor_instance.statements)


def test_read_failure_does_not_advance_watermark(monkeypatch):
    conn = FakeConnection()
    base = conn.cursor_instance.execute

    def execute(sql, params=()):
        base(sql, params)
        if 'SELECT LOCDADCOD AS scan_id' in sql:
            raise RuntimeError('connection interrupted')

    monkeypatch.setattr(conn.cursor_instance, 'execute', execute)
    monkeypatch.setattr(ingestor, 'get_connection', lambda: conn)
    with pytest.raises(RuntimeError, match='connection interrupted'):
        ingestor.poll_once()
    assert not any('SET last_external_id' in sql for sql, _ in conn.cursor_instance.statements)


def test_replay_clips_to_retained_receipt_window(monkeypatch):
    conn = FakeConnection()
    base = conn.cursor_instance.execute
    scans = []

    def execute(sql, params=()):
        base(sql, params)
        if 'SELECT last_external_id' in sql:
            conn.cursor_instance.one = {'last_external_id': 30_000}
        elif 'SELECT LOCDADCOD AS scan_id' in sql:
            scans.append(params)
            conn.cursor_instance.many = []
        elif 'SELECT external_position_id FROM monitoramento.source_ingestion_failures' in sql:
            conn.cursor_instance.many = []

    monkeypatch.setattr(conn.cursor_instance, 'execute', execute)
    monkeypatch.setattr(ingestor, 'get_connection', lambda: conn)
    state = ingestor.ReplayState(cursor=10_000, upper=25_000)
    assert ingestor.poll_once(state) == 0
    assert scans[-1] == (ingestor.rewind_start(30_000), 25_000, ingestor.BATCH_SIZE)
