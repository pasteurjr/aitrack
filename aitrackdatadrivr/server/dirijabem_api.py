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

@dirijabem_bp.route('/user/<int:codusu>/position', methods=['GET'])
def get_user_position(codusu):
    """Returns current position of user's active trip"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                v.CODVIA,
                ST_Y(l.coords) as lat,
                ST_X(l.coords) as lon,
                l.DATAHORA as timestamp,
                l.VELATU as speed
            FROM viagem v
            JOIN localizacaodados l ON l.CODVIA = v.CODVIA
            WHERE v.CODUSU = %s AND v.DATAHORFIN = '1900-01-01 00:00:00'
            ORDER BY l.DATAHORA DESC
            LIMIT 1
        """, (codusu,))

        result = cursor.fetchone()
        cursor.close()
        conn.close()

        if result:
            return jsonify({
                "codvia": result['CODVIA'],
                "lat": float(result['lat']) if result['lat'] else None,
                "lon": float(result['lon']) if result['lon'] else None,
                "timestamp": result['timestamp'].isoformat() if result['timestamp'] else None,
                "speed": float(result['speed']) if result['speed'] else 0.0
            })
        else:
            return jsonify({"status": "no_active_trip"}), 404

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@dirijabem_bp.route('/user/<int:codusu>/last-point', methods=['GET'])
def get_user_last_point(codusu):
    """Returns ONLY the last point of active trip (incremental fetch)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                ST_Y(l.coords) as lat,
                ST_X(l.coords) as lon,
                l.DATAHORA as timestamp,
                l.VELATU as speed
            FROM viagem v
            JOIN localizacaodados l ON l.CODVIA = v.CODVIA
            WHERE v.CODUSU = %s AND v.DATAHORFIN = '1900-01-01 00:00:00'
            ORDER BY l.DATAHORA DESC
            LIMIT 1
        """, (codusu,))

        point = cursor.fetchone()
        cursor.close()
        conn.close()

        if point and point['lat'] is not None and point['lon'] is not None:
            return jsonify({
                "lat": float(point['lat']),
                "lon": float(point['lon']),
                "timestamp": point['timestamp'].isoformat() if point['timestamp'] else None,
                "speed": float(point['speed']) if point['speed'] else 0.0
            })
        else:
            return jsonify(None)

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@dirijabem_bp.route('/user/<int:codusu>/route', methods=['GET'])
def get_user_route(codusu):
    """Returns all points of active trip"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First check if there's an active trip
        cursor.execute("""
            SELECT CODVIA, DATAHORFIN
            FROM viagem
            WHERE CODUSU = %s AND DATAHORFIN = '1900-01-01 00:00:00'
            ORDER BY DATAHORINI DESC
            LIMIT 1
        """, (codusu,))

        active_trip = cursor.fetchone()
        print(f"[API-ROUTE] User {codusu}: Active trip = {active_trip}")

        if not active_trip:
            cursor.close()
            conn.close()
            print(f"[API-ROUTE] User {codusu}: No active trip found")
            return jsonify([])

        codvia = active_trip['CODVIA']
        print(f"[API-ROUTE] User {codusu}: Fetching points for CODVIA={codvia}")

        cursor.execute("""
            SELECT
                ST_Y(l.coords) as lat,
                ST_X(l.coords) as lon,
                l.DATAHORA as timestamp,
                l.VELATU as speed
            FROM localizacaodados l
            WHERE l.CODVIA = %s
            ORDER BY l.DATAHORA ASC
        """, (codvia,))

        points = cursor.fetchall()
        print(f"[API-ROUTE] User {codusu}: Found {len(points)} points")

        cursor.close()
        conn.close()

        # Format points
        formatted_points = []
        for point in points:
            if point['lat'] is not None and point['lon'] is not None:
                formatted_points.append({
                    "lat": float(point['lat']),
                    "lon": float(point['lon']),
                    "timestamp": point['timestamp'].isoformat() if point['timestamp'] else None,
                    "speed": float(point['speed']) if point['speed'] else 0.0
                })

        print(f"[API-ROUTE] User {codusu}: Returning {len(formatted_points)} formatted points")
        if len(formatted_points) > 0:
            print(f"[API-ROUTE] First point: lat={formatted_points[0]['lat']}, lon={formatted_points[0]['lon']}")

        return jsonify(formatted_points)

    except Exception as e:
        return jsonify({"error": str(e)}), 500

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
