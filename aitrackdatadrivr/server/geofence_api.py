"""API operacional de criação e consulta de cercas eletrônicas."""

import logging
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, jsonify, request

from . import geofence_db
from . import geofence_assignment_db
from . import geofence_engine
from . import geofence_live_db
from .geofence_geometry import normalize_geometry
from .tenant_scope import trusted_actor


geofence_bp = Blueprint('geofences', __name__, url_prefix='/api/geofences')
logger = logging.getLogger(__name__)
VALID_RULES = {'allowed', 'forbidden'}
VALID_STATUS = {'draft', 'active', 'inactive'}


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name} deve ser inteiro') from exc
    if not minimum <= value <= maximum:
        raise ValueError(f'{name} deve estar entre {minimum} e {maximum}')
    return value


def _optional_text(data, field: str, maximum: int):
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > maximum:
        raise ValueError(f'{field} deve ter no máximo {maximum} caracteres')
    return value.strip() or None


def _assignment_policy_payload(data):
    expected_version = data.get('expected_version')
    if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
        raise ValueError('expected_version deve ser inteiro positivo')
    timezone_name = str(data.get('timezone_name') or '').strip()
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError('timezone_name inválido') from exc
    dwell = data.get('dwell_threshold_seconds')
    if dwell is not None and (
        not isinstance(dwell, int) or isinstance(dwell, bool) or not 1 <= dwell <= 2_592_000
    ):
        raise ValueError('dwell_threshold_seconds deve estar entre 1 e 2592000')
    raw_schedules = data.get('schedules', [])
    if not isinstance(raw_schedules, list) or len(raw_schedules) > 50:
        raise ValueError('schedules deve ser lista com até 50 janelas')
    schedules = []
    seen = set()
    for item in raw_schedules:
        if not isinstance(item, dict):
            raise ValueError('janela de agenda inválida')
        day = item.get('day_of_week')
        if not isinstance(day, int) or isinstance(day, bool) or not 0 <= day <= 6:
            raise ValueError('day_of_week deve estar entre 0 e 6')
        try:
            start = time.fromisoformat(str(item.get('start_time')))
            end = time.fromisoformat(str(item.get('end_time')))
        except ValueError as exc:
            raise ValueError('start_time/end_time devem usar HH:MM[:SS]') from exc
        crosses = bool(item.get('crosses_midnight', end <= start))
        if (not crosses and end <= start) or (crosses and end > start):
            raise ValueError('janela e crosses_midnight são incompatíveis')
        normalized = (day, start.isoformat(), end.isoformat(), crosses)
        if normalized in seen:
            raise ValueError('janela duplicada')
        seen.add(normalized)
        schedules.append({
            'day_of_week': day, 'start_time': start.isoformat(),
            'end_time': end.isoformat(), 'crosses_midnight': crosses,
        })
    week_seconds = 7 * 86_400
    intervals = []
    for schedule in schedules:
        start = time.fromisoformat(schedule['start_time'])
        end = time.fromisoformat(schedule['end_time'])
        start_second = (
            schedule['day_of_week'] * 86_400 + start.hour * 3600
            + start.minute * 60 + start.second
        )
        end_second = (
            schedule['day_of_week'] * 86_400 + end.hour * 3600
            + end.minute * 60 + end.second
            + (86_400 if schedule['crosses_midnight'] else 0)
        )
        intervals.append((start_second, end_second))
    for index, first in enumerate(intervals):
        for second in intervals[index + 1:]:
            if any(
                max(first[0], second[0] + shift) < min(first[1], second[1] + shift)
                for shift in (-week_seconds, 0, week_seconds)
            ):
                raise ValueError('janelas de agenda não podem se sobrepor')
    return {
        'expected_version': expected_version,
        'timezone_name': timezone_name,
        'dwell_threshold_seconds': dwell,
        'schedules': schedules,
        'actor_id': _operator(data),
    }


def _creation_payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('Corpo JSON é obrigatório')
    nome = data.get('nome')
    if not isinstance(nome, str) or not 1 <= len(nome.strip()) <= 150:
        raise ValueError('nome deve ter entre 1 e 150 caracteres')
    regra = data.get('regra')
    if regra not in VALID_RULES:
        raise ValueError('regra deve ser allowed ou forbidden')
    status = data.get('status', 'draft')
    if status not in VALID_STATUS:
        raise ValueError('status deve ser draft, active ou inactive')
    actor_id = trusted_actor()['id']
    if not 1 <= len(actor_id) <= 100:
        raise ValueError('operator.id deve ter entre 1 e 100 caracteres')
    change_reason = str(data.get('change_reason') or 'Criação inicial').strip()
    if not 1 <= len(change_reason) <= 300:
        raise ValueError('change_reason deve ter entre 1 e 300 caracteres')
    return {
        'nome': nome.strip(),
        'descricao': _optional_text(data, 'descricao', 5000),
        'regra': regra,
        'status': status,
        'owner_ref': _optional_text(data, 'owner_ref', 100),
        'actor_id': actor_id,
        'change_reason': change_reason,
    }, normalize_geometry(data.get('geometry'))


def _mutation_payload(require_geometry: bool = False):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('Corpo JSON é obrigatório')
    expected_version = data.get('expected_version')
    if (
        not isinstance(expected_version, int)
        or isinstance(expected_version, bool)
        or expected_version < 1
    ):
        raise ValueError('expected_version deve ser inteiro positivo')
    operator = data.get('operator')
    if not isinstance(operator, dict):
        raise ValueError('operator é obrigatório')
    actor_id = str(operator.get('id') or '').strip()
    actor_name = str(operator.get('name') or '').strip()
    if not 1 <= len(actor_id) <= 100:
        raise ValueError('operator.id deve ter entre 1 e 100 caracteres')
    if not 1 <= len(actor_name) <= 150:
        raise ValueError('operator.name deve ter entre 1 e 150 caracteres')
    change_reason = str(data.get('change_reason') or '').strip()
    if not 3 <= len(change_reason) <= 300:
        raise ValueError('change_reason deve ter entre 3 e 300 caracteres')
    result = {
        'expected_version': expected_version,
        'actor_id': actor_id,
        'change_reason': change_reason,
    }
    if not require_geometry:
        return result
    nome = data.get('nome')
    if not isinstance(nome, str) or not 1 <= len(nome.strip()) <= 150:
        raise ValueError('nome deve ter entre 1 e 150 caracteres')
    if data.get('regra') not in VALID_RULES:
        raise ValueError('regra deve ser allowed ou forbidden')
    if data.get('status') not in VALID_STATUS:
        raise ValueError('status deve ser draft, active ou inactive')
    result.update({
        'nome': nome.strip(),
        'descricao': _optional_text(data, 'descricao', 5000),
        'regra': data['regra'],
        'status': data['status'],
        'owner_ref': _optional_text(data, 'owner_ref', 100),
    })
    geometry = normalize_geometry(data['geometry']) if data.get('geometry') else None
    return result, geometry


def _mutation_error(exc, operation: str):
    if isinstance(exc, geofence_db.GeofenceNotFound):
        return jsonify({'code': 'GEOFENCE_NOT_FOUND', 'error': 'Cerca não encontrada'}), 404
    if isinstance(exc, geofence_db.GeofenceConflict):
        return jsonify({
            'code': 'GEOFENCE_VERSION_CONFLICT',
            'error': 'A cerca foi alterada. Recarregue antes de tentar novamente.',
        }), 409
    if isinstance(exc, geofence_db.GeofenceArchived):
        return jsonify({'code': 'GEOFENCE_ARCHIVED', 'error': 'Cerca arquivada não pode ser alterada'}), 409
    if isinstance(exc, geofence_db.GeofenceHasActiveAssignments):
        return jsonify({
            'code': 'GEOFENCE_HAS_ACTIVE_ASSIGNMENTS',
            'error': 'Desative as atribuições antes de arquivar a cerca.',
            'active_assignments': exc.count,
        }), 409
    if isinstance(exc, ValueError):
        return jsonify({'code': 'INVALID_GEOFENCE', 'error': str(exc)}), 400
    logger.exception('Erro ao %s cerca', operation)
    return jsonify({
        'code': 'GEOFENCE_MUTATION_FAILED',
        'error': f'Não foi possível {operation} a cerca',
    }), 500


def _operator(data):
    return trusted_actor()['id']


def _assignment_error(exc):
    if isinstance(exc, geofence_assignment_db.AssignmentNotFound):
        return jsonify({'code': 'ASSIGNMENT_NOT_FOUND', 'error': 'Cerca ou atribuição não encontrada'}), 404
    if isinstance(exc, geofence_assignment_db.AssignmentConflict):
        return jsonify({'code': 'ASSIGNMENT_CONFLICT', 'error': 'Alvo já atribuído ou vínculo atualizado por outro operador'}), 409
    if isinstance(exc, geofence_assignment_db.InvalidAssignmentTarget):
        return jsonify({'code': 'INVALID_ASSIGNMENT_TARGET', 'error': 'Alvo de atribuição inválido'}), 400
    if isinstance(exc, ValueError):
        return jsonify({'code': 'INVALID_ASSIGNMENT', 'error': str(exc)}), 400
    logger.exception('Erro manipulando atribuição de cerca')
    return jsonify({'code': 'ASSIGNMENT_UNAVAILABLE', 'error': 'Não foi possível manipular a atribuição'}), 500


@geofence_bp.route('', methods=['GET'])
def list_geofences():
    try:
        limit = _bounded_int('limit', 50, 1, 200)
        offset = _bounded_int('offset', 0, 0, 1_000_000)
        status = request.args.get('status')
        regra = request.args.get('regra')
        if status is not None and status not in VALID_STATUS | {'archived'}:
            raise ValueError('status inválido')
        if regra is not None and regra not in VALID_RULES:
            raise ValueError('regra inválida')
        search = request.args.get('search')
        if search is not None:
            search = search.strip()
            if not search or len(search) > 100:
                raise ValueError('search deve ter entre 1 e 100 caracteres')
        fences, total = geofence_db.list_geofences(
            {'status': status, 'regra': regra, 'search': search}, limit, offset,
        )
        return jsonify({
            'schema_version': 'geofence-list.v1',
            'total': total,
            'limit': limit,
            'offset': offset,
            'geofences': fences,
        })
    except ValueError as exc:
        return jsonify({'code': 'INVALID_GEOFENCE_FILTER', 'error': str(exc)}), 400
    except Exception:
        logger.exception('Erro listando cercas')
        return jsonify({
            'code': 'GEOFENCES_UNAVAILABLE',
            'error': 'Não foi possível consultar as cercas',
        }), 500


@geofence_bp.route('/live-state', methods=['GET'])
def live_geofence_state():
    try:
        limit = _bounded_int('limit', 200, 1, 200)
        geofences = geofence_live_db.get_live_state(limit=limit)
        return jsonify({
            'schema_version': 'geofence-live-state.v1',
            'generated_at': datetime.now().isoformat(),
            'refresh_after_seconds': 5,
            'geofences': geofences,
        })
    except ValueError as exc:
        return jsonify({'code': 'INVALID_GEOFENCE_LIVE_FILTER', 'error': str(exc)}), 400
    except Exception:
        logger.exception('Erro consultando estado ao vivo das cercas')
        return jsonify({
            'code': 'GEOFENCE_LIVE_STATE_UNAVAILABLE',
            'error': 'Não foi possível consultar o estado ao vivo das cercas',
        }), 500


@geofence_bp.route('/<string:reference>', methods=['GET'])
def get_geofence(reference: str):
    try:
        fence = geofence_db.get_geofence(reference)
        if fence is None:
            return jsonify({
                'code': 'GEOFENCE_NOT_FOUND', 'error': 'Cerca não encontrada',
            }), 404
        return jsonify({'schema_version': 'geofence-detail.v1', 'geofence': fence})
    except Exception:
        logger.exception('Erro consultando cerca %s', reference)
        return jsonify({
            'code': 'GEOFENCE_UNAVAILABLE',
            'error': 'Não foi possível consultar a cerca',
        }), 500


@geofence_bp.route('', methods=['POST'])
def create_geofence():
    try:
        data, geometry = _creation_payload()
        fence = geofence_db.create_geofence(data, geometry)
        return jsonify({'schema_version': 'geofence-detail.v1', 'geofence': fence}), 201
    except ValueError as exc:
        return jsonify({'code': 'INVALID_GEOFENCE', 'error': str(exc)}), 400
    except Exception:
        logger.exception('Erro criando cerca')
        return jsonify({
            'code': 'GEOFENCE_CREATE_FAILED',
            'error': 'Não foi possível criar a cerca',
        }), 500


@geofence_bp.route('/<string:reference>', methods=['PUT'])
def update_geofence(reference: str):
    try:
        data, geometry = _mutation_payload(require_geometry=True)
        fence = geofence_db.update_geofence(reference, data, geometry)
        return jsonify({'schema_version': 'geofence-detail.v1', 'geofence': fence})
    except Exception as exc:
        return _mutation_error(exc, 'atualizar')


@geofence_bp.route('/<string:reference>', methods=['DELETE'])
def archive_geofence(reference: str):
    try:
        data = _mutation_payload()
        fence = geofence_db.archive_geofence(reference, data)
        return jsonify({'schema_version': 'geofence-detail.v1', 'geofence': fence})
    except Exception as exc:
        return _mutation_error(exc, 'arquivar')


@geofence_bp.route('/assignment-options', methods=['GET'])
def assignment_options():
    try:
        return jsonify({
            'schema_version': 'geofence-assignment-options.v1',
            **geofence_assignment_db.assignment_options(),
        })
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/monitoring-groups', methods=['POST'])
def create_monitoring_group():
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('Corpo JSON é obrigatório')
        nome = str(data.get('nome') or '').strip()
        if not 1 <= len(nome) <= 150:
            raise ValueError('nome deve ter entre 1 e 150 caracteres')
        vehicle_ids = data.get('vehicle_ids', [])
        driver_ids = data.get('driver_ids', [])
        if not isinstance(vehicle_ids, list) or not isinstance(driver_ids, list):
            raise ValueError('vehicle_ids e driver_ids devem ser listas')
        ids = vehicle_ids + driver_ids
        if not ids or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in ids):
            raise ValueError('grupo deve possuir ao menos um membro válido')
        group = geofence_assignment_db.create_group({
            'nome': nome,
            'descricao': _optional_text(data, 'descricao', 5000),
            'owner_ref': _optional_text(data, 'owner_ref', 100),
            'vehicle_ids': sorted(set(vehicle_ids)),
            'driver_ids': sorted(set(driver_ids)),
            'actor_id': _operator(data),
        })
        return jsonify({'schema_version': 'monitoring-group.v1', 'group': group}), 201
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/<string:reference>/assignments', methods=['GET'])
def list_geofence_assignments(reference: str):
    try:
        include_inactive = request.args.get('include_inactive', 'false').lower()
        if include_inactive not in {'true', 'false', '1', '0'}:
            raise ValueError('include_inactive deve ser booleano')
        assignments = geofence_assignment_db.list_assignments(
            reference, include_inactive in {'true', '1'},
        )
        return jsonify({
            'schema_version': 'geofence-assignments.v1',
            'assignments': assignments,
        })
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/<string:reference>/assignments', methods=['POST'])
def assign_geofence_target(reference: str):
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('Corpo JSON é obrigatório')
        target_type = data.get('target_type')
        target_id = data.get('target_id')
        if target_type not in {'vehicle', 'driver', 'group'}:
            raise ValueError('target_type inválido')
        if not isinstance(target_id, int) or isinstance(target_id, bool) or target_id <= 0:
            raise ValueError('target_id deve ser inteiro positivo')
        assignment = geofence_assignment_db.assign_target(reference, {
            'target_type': target_type,
            'target_id': target_id,
            'actor_id': _operator(data),
        })
        geofence_engine.clear_assignment_cache()
        return jsonify({'schema_version': 'geofence-assignment.v1', 'assignment': assignment}), 201
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/<string:reference>/assignments/<int:assignment_id>', methods=['DELETE'])
def deactivate_geofence_assignment(reference: str, assignment_id: int):
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('Corpo JSON é obrigatório')
        expected_version = data.get('expected_version')
        if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
            raise ValueError('expected_version deve ser inteiro positivo')
        assignment = geofence_assignment_db.deactivate_assignment(reference, assignment_id, {
            'expected_version': expected_version,
            'actor_id': _operator(data),
        })
        geofence_engine.clear_assignment_cache()
        return jsonify({'schema_version': 'geofence-assignment.v1', 'assignment': assignment})
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/<string:reference>/assignments/<int:assignment_id>', methods=['PUT'])
def update_geofence_assignment_policy(reference: str, assignment_id: int):
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('Corpo JSON é obrigatório')
        assignment = geofence_assignment_db.update_assignment_policy(
            reference, assignment_id, _assignment_policy_payload(data),
        )
        geofence_engine.clear_assignment_cache()
        return jsonify({
            'schema_version': 'geofence-assignment.v1',
            'assignment': assignment,
        })
    except Exception as exc:
        return _assignment_error(exc)


@geofence_bp.route('/crossing-reviews', methods=['GET'])
def list_crossing_reviews():
    from .geofence_review_db import list_reviews
    try:
        reviews = list_reviews(request.args.get('status', 'pending'), _bounded_int('limit', 100, 1, 200))
        return jsonify({'schema_version': 'geofence-reviews.v1', 'reviews': reviews})
    except ValueError as error:
        return jsonify({'error': str(error)}), 400


@geofence_bp.route('/crossing-reviews/<int:review_id>/decision', methods=['POST'])
def decide_crossing_review(review_id):
    from .geofence_review_db import ReviewConflict, decide_review
    try:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise ValueError('Corpo JSON obrigatório')
        result = decide_review(review_id, payload)
        return jsonify({'review': result})
    except ReviewConflict as error:
        return jsonify({'error': str(error), 'code': 'REVIEW_VERSION_CONFLICT'}), 409
    except LookupError as error:
        return jsonify({'error': str(error)}), 404
    except ValueError as error:
        return jsonify({'error': str(error)}), 400


@geofence_bp.route('/crossing-reviews/<int:review_id>/agents', methods=['GET'])
def crossing_review_agents(review_id):
    from .geofence_review_agents import review_and_agents
    try:
        _, configs = review_and_agents(review_id)
        return jsonify({'agents': [
            {'agent_key': item['agent_key'], 'display_name': item['display_name'],
             'provider_code': item['provider_code'], 'model_code': item['model_code']}
            for item in configs
        ]})
    except LookupError as error:
        return jsonify({'error': str(error)}), 404


@geofence_bp.route('/crossing-reviews/<int:review_id>/analyze', methods=['POST'])
def analyze_crossing_review(review_id):
    from .geofence_review_agents import analyze_review
    try:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise ValueError('Corpo JSON obrigatório')
        run = analyze_review(review_id, str(payload.get('agent_key') or ''))
        return jsonify({'run': run})
    except LookupError as error:
        return jsonify({'error': str(error)}), 404
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
