from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from server.health_service import evaluate_source_health, sanitize_reason, status_from_age


def test_health_age_thresholds_are_deterministic():
    assert status_from_age(None, 60, 120) == 'unknown'
    assert status_from_age(59, 60, 120) == 'healthy'
    assert status_from_age(60, 60, 120) == 'degraded'
    assert status_from_age(120, 60, 120) == 'outage'


def test_health_reason_never_exposes_credentials():
    value = sanitize_reason(
        'token=abc password:xyz Authorization: Bearer bearer-value '
        'url=https://user:url-password@provider {"api_key":"json-value"}'
    )
    for secret in ('abc', 'xyz', 'bearer-value', 'url-password', 'json-value'):
        assert secret not in value
    assert value.count('[REDACTED]') >= 5


def test_health_schema_has_components_and_transition_history():
    sql = (Path(__file__).parents[1] / 'migrations' / '066_create_component_health.sql').read_text()
    for component in ('tracker_ingestion', 'dirijabem_ingestion', 'ai_provider',
                      'message_provider', 'voice_provider', 'action_worker', 'database'):
        assert component in sql
    assert 'health_transitions' in sql


@pytest.mark.parametrize(('age', 'status', 'code'), [
    (None, 'unknown', 'SOURCE_NO_RECEIPT'),
    (-1, 'unknown', 'SOURCE_CLOCK_AHEAD'),
    (59, 'healthy', None),
    (60, 'degraded', 'SOURCE_TELEMETRY_LATE'),
    (119, 'degraded', 'SOURCE_TELEMETRY_LATE'),
    (120, 'outage', 'SOURCE_TELEMETRY_TIMEOUT'),
])
def test_source_health_compares_confirmed_receipt_with_current_time(age, status, code):
    now = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
    local_receipt = (now - timedelta(seconds=age)).astimezone().replace(tzinfo=None) if age is not None else None
    result = evaluate_source_health({'status': 'healthy', 'last_success_at': local_receipt}, now)
    assert result['status'] == status
    assert result['reason_code'] == code
    assert result['lag_seconds'] == (age if age is not None and age >= 0 else None)


@pytest.mark.parametrize('status', ['outage', 'degraded', 'unknown'])
def test_recent_receipt_does_not_override_explicit_source_status(status):
    now = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
    result = evaluate_source_health({
        'status': status, 'last_success_at': now - timedelta(seconds=3), 'reason': 'token=secret',
    }, now)
    assert result['status'] == status
    assert result['reason_sanitized'] == 'token=[REDACTED]'
