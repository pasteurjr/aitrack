"""
Dirijabem REST API
Endpoints for trip replay management
"""

import logging

from flask import Blueprint, jsonify, request
import mysql.connector
from dirijabem_simulator import get_replay_manager
from .db_config import database_config
from .tenant_access import source_id_visible
from .tenant_scope import current_tenant_id

# Create blueprint
dirijabem_bp = Blueprint('dirijabem', __name__, url_prefix='/api/dirijabem')

LOGGER = logging.getLogger(__name__)

def get_db_connection():
    """Get database connection"""
    return mysql.connector.connect(**database_config('dirijabem'))

@dirijabem_bp.before_request
def require_dirijabem_user_scope():
    codusu = (request.view_args or {}).get('codusu')
    if codusu is not None and not source_id_visible('dirijabem', codusu):
        return jsonify({'code': 'DIRIJABEM_USER_NOT_FOUND'}), 404
    if codusu is not None and request.method == 'POST' and request.endpoint in {
        'dirijabem.start_user_trip', 'dirijabem.start_synthetic_trip',
    }:
        with get_db_connection() as conn, conn.cursor(dictionary=True) as cursor:
            cursor.execute('SELECT NOMUSU FROM dirijabem.usuario WHERE CODUSU=%s', (codusu,))
            row = cursor.fetchone()
        if not row or not str(row['NOMUSU'] or '').upper().startswith(('SIMULADO ', 'SIMULADO+')):
            return jsonify({'code': 'SIMULATION_REQUIRES_DEDICATED_USER',
                            'error': 'Use um cadastro SIMULADO exclusivo para gerar ou reproduzir viagens.'}), 409


@dirijabem_bp.route('/users', methods=['GET'])
def get_users():
    """Lista identidades Dirija Bem habilitadas para a empresa da sessão."""
    tenant_id = current_tenant_id()
    try:
        with get_db_connection() as conn, conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT u.CODUSU AS codusu,
                       COALESCE(NULLIF(TRIM(u.NOMUSU), ''), CONCAT('Motorista ', u.CODUSU)) AS name
                  FROM monitoramento.tenant_source_bindings b
                  JOIN monitoramento.motorista_identidades i
                    ON i.fonte_codigo = 'dirijabem' AND i.tipo_identidade = 'user_id'
                   AND i.valor_externo = b.external_value AND i.ativo = TRUE
                  JOIN monitoramento.motoristas m ON m.id = i.driver_id AND m.ativo = TRUE
                  JOIN dirijabem.usuario u
                    ON u.CODUSU = CAST(b.external_value AS UNSIGNED)
                 WHERE b.tenant_id = %s AND b.source_code = 'dirijabem'
                   AND b.external_type = 'user_id' AND b.status = 'active'
                   AND b.external_value REGEXP '^[1-9][0-9]{0,9}$'
                 ORDER BY name, codusu
            """, (tenant_id,))
            return jsonify(cursor.fetchall())
    except mysql.connector.Error:
        LOGGER.exception('Falha ao consultar motoristas Dirija Bem')
        return jsonify({'code': 'DIRIJABEM_DIRECTORY_UNAVAILABLE'}), 503

@dirijabem_bp.route('/user/<int:codusu>/start', methods=['POST'])
def start_user_trip(codusu):
    """Starts or resumes trip for user"""
    try:
        manager = get_replay_manager()
        success = manager.start_user_trip(codusu)

        if success:
            return jsonify({"status": "started", "codusu": codusu})
        else:
            return jsonify({"status": "error", "message": "User not found"}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@dirijabem_bp.route('/user/<int:codusu>/start-synthetic', methods=['POST'])
def start_synthetic_trip(codusu):
    """
    Inicia uma viagem sintética (não replay) para um usuário

    Body params (optional):
        - profile: 'excellent', 'good', 'average', 'poor', 'aggressive'
    """
    try:
        manager = get_replay_manager()

        # Get driver profile from request body (optional)
        data = request.get_json() or {}
        driver_profile = data.get('profile', None)

        # Start synthetic trip
        codvia, actual_profile = manager.start_synthetic_trip(codusu, driver_profile)

        if codvia:
            return jsonify({
                "status": "started",
                "type": "synthetic",
                "codusu": codusu,
                "codvia": codvia,
                "profile": actual_profile,
                "message": f"Viagem sintética iniciada (perfil: {actual_profile})"
            })
        else:
            return jsonify({
                "status": "error",
                "message": "Falha ao criar viagem sintética"
            }), 500

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@dirijabem_bp.route('/user/<int:codusu>/stop', methods=['POST'])
def stop_user_trip(codusu):
    """Stops active trip for user"""
    try:
        manager = get_replay_manager()
        success = manager.stop_user_trip(codusu)

        if success:
            return jsonify({"status": "stopped", "codusu": codusu})
        else:
            return jsonify({"status": "not_active", "message": "No active trip"}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

def _trip_source():
    source = request.args.get('source', 'live')
    if source not in {'live', 'simulation'}:
        raise ValueError('Origem da viagem inválida')
    return source


def _select_trip(cursor, codusu, source):
    # Estas placas são marcadores emitidos pelos três geradores legados.
    # A consulta do celular sempre exclui essas viagens, mesmo com data recente.
    synthetic = "(v.PLACA REGEXP '^SIM-D[0-9]+$' OR v.PLACA IN ('REPLAY','SYNTHETIC'))"
    origin = synthetic if source == 'simulation' else f"(v.PLACA IS NULL OR NOT {synthetic})"
    cursor.execute(f"""
        SELECT v.CODVIA,v.PLACA
          FROM dirijabem.viagem v
         WHERE v.CODUSU=%s AND {origin}
           AND EXISTS (SELECT 1 FROM dirijabem.localizacaodados l WHERE l.CODVIA=v.CODVIA)
         ORDER BY v.DATAHORINI DESC,v.CODVIA DESC LIMIT 1
    """, (codusu,))
    return cursor.fetchone()


def _point(row, trip, source):
    return {
        'codvia': trip['CODVIA'], 'position_id': row['position_id'],
        'lat': float(row['lat']), 'lon': float(row['lon']),
        'timestamp': row['timestamp'].isoformat() if row['timestamp'] else None,
        'speed': float(row['speed'] or 0),
        'source_kind': source, 'age_seconds': row.get('age_seconds'),
        'is_recent': row.get('age_seconds') is not None and -30 <= row['age_seconds'] <= 120,
    }


def _latest_user_point(codusu):
    source = _trip_source()
    with get_db_connection() as conn, conn.cursor(dictionary=True) as cursor:
        trip = _select_trip(cursor, codusu, source)
        if not trip:
            return None
        cursor.execute("""
            SELECT LOCDADCOD AS position_id,ST_Y(coords) AS lat,ST_X(coords) AS lon,
                   DATAHORA AS timestamp,VELATU AS speed,
                   TIMESTAMPDIFF(SECOND,DATAHORA,NOW()) AS age_seconds
              FROM dirijabem.localizacaodados WHERE CODVIA=%s AND coords IS NOT NULL
             ORDER BY LOCDADCOD DESC LIMIT 1
        """, (trip['CODVIA'],))
        row = cursor.fetchone()
        return _point(row, trip, source) if row and row['lat'] is not None and row['lon'] is not None else None


@dirijabem_bp.route('/user/<int:codusu>/position', methods=['GET'])
def get_user_position(codusu):
    try:
        point = _latest_user_point(codusu)
        return jsonify(point or {'status': 'no_telemetry'}), 200 if point else 404
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
    except Exception:
        LOGGER.exception('Falha ao consultar a posição Dirija Bem')
        return jsonify({'error': 'Posição Dirija Bem indisponível'}), 503


@dirijabem_bp.route('/user/<int:codusu>/last-point', methods=['GET'])
def get_user_last_point(codusu):
    try:
        return jsonify(_latest_user_point(codusu))
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
    except Exception:
        LOGGER.exception('Falha ao consultar a última posição Dirija Bem')
        return jsonify({'error': 'Posição Dirija Bem indisponível'}), 503


@dirijabem_bp.route('/user/<int:codusu>/route', methods=['GET'])
def get_user_route(codusu):
    try:
        source = _trip_source()
        with get_db_connection() as conn, conn.cursor(dictionary=True) as cursor:
            trip = _select_trip(cursor, codusu, source)
            if not trip:
                return jsonify([])
            cursor.execute("""
                SELECT LOCDADCOD AS position_id,ST_Y(coords) AS lat,ST_X(coords) AS lon,
                       DATAHORA AS timestamp,VELATU AS speed,
                       TIMESTAMPDIFF(SECOND,DATAHORA,NOW()) AS age_seconds
                  FROM dirijabem.localizacaodados
                 WHERE CODVIA=%s AND coords IS NOT NULL
                 ORDER BY LOCDADCOD DESC LIMIT 5000
            """, (trip['CODVIA'],))
            rows = cursor.fetchall()
            return jsonify([_point(row, trip, source) for row in reversed(rows)
                            if row['lat'] is not None and row['lon'] is not None])
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
    except Exception:
        LOGGER.exception('Falha ao consultar a rota Dirija Bem')
        return jsonify({'error': 'Rota Dirija Bem indisponível'}), 503

@dirijabem_bp.route('/user/<int:codusu>/status', methods=['GET'])
def get_user_status(codusu):
    """Returns status of user's trip (active/inactive)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                v.CODVIA,
                v.DATAHORINI as start_time,
                COUNT(l.LOCDADCOD) as points_count
            FROM viagem v
            LEFT JOIN localizacaodados l ON l.CODVIA = v.CODVIA
            WHERE v.CODUSU = %s AND v.DATAHORFIN = '1900-01-01 00:00:00'
            GROUP BY v.CODVIA, v.DATAHORINI
            ORDER BY v.DATAHORINI DESC
            LIMIT 1
        """, (codusu,))

        result = cursor.fetchone()
        cursor.close()
        conn.close()

        if result:
            return jsonify({
                "status": "active",
                "codvia": result['CODVIA'],
                "start_time": result['start_time'].isoformat() if result['start_time'] else None,
                "points_count": result['points_count']
            })
        else:
            return jsonify({"status": "inactive"})

    except Exception as e:
        return jsonify({"error": str(e)}), 500
