import os
from flask import Flask, jsonify, request
from flask_cors import CORS
import mysql.connector
import datetime
from .env_loader import load_dotenv
from .db_config import database_config
from .tenant_access import binding_exists, source_id_visible, tracker_devices_for_request
from .tenant_scope import current_tenant_id

# carrega .env (config/.env ou .env)
load_dotenv()

DB_CONFIG = database_config()

app = Flask(__name__)
cors_origins = [item.strip() for item in os.getenv(
    'AITRACK_CORS_ORIGINS', 'http://localhost:3001,http://localhost:3003'
).split(',') if item.strip()]
CORS(app, resources={r"/api/*": {"origins": cors_origins}}, supports_credentials=True)

# Função helper para converter datetimes para o formato ISO
def format_results(results):
    for row in results:
        if 'DATAHORA' in row and isinstance(row['DATAHORA'], datetime.datetime):
            row['DATAHORA'] = row['DATAHORA'].isoformat()
    return results

@app.route('/api/posicoes', methods=['GET'])
def get_latest_positions():
    """Busca veículos que transmitiram nos últimos 10 minutos (ONLINE) com posições."""
    try:
        with mysql.connector.connect(**DB_CONFIG) as conn:
            with conn.cursor(dictionary=True) as cursor:
                tenant = current_tenant_id(required=False)
                ownership = f" AND {binding_exists('tracker', 'device_id', 'v.VEI_DEVICE_ID')}" if tenant else ''
                query = f"""
                    SELECT
                        v.VEICOD,
                        v.VEIPLACA,
                        v.VEI_DEVICE_ID,
                        ST_Y(l.LOCLATLONG) as latitude,
                        ST_X(l.LOCLATLONG) as longitude,
                        l.VELATU as velocidade_kmh,
                        l.DATAHORA
                    FROM
                        localizacao l
                    INNER JOIN (
                        SELECT FK_VEICOD, MAX(DATAHORA) as max_datahora
                        FROM localizacao
                        GROUP BY FK_VEICOD
                    ) AS latest ON l.FK_VEICOD = latest.FK_VEICOD AND l.DATAHORA = latest.max_datahora
                    JOIN
                        veiculos v ON l.FK_VEICOD = v.VEICOD
                    WHERE
                        l.DATAHORA >= DATE_SUB(NOW(), INTERVAL 10 MINUTE){ownership}
                    ORDER BY
                        v.VEICOD ASC;
                """
                cursor.execute(query, (tenant,) if tenant else ())
                positions = cursor.fetchall()
                return jsonify(format_results(positions))
    except mysql.connector.Error as err:
        return jsonify({"erro": f"Erro de banco de dados: {err}"}), 500

@app.route('/api/test', methods=['GET'])
def test_route():
    return jsonify({"message": "A rota de teste funcionou!"})

def _tracker_position_visible(cursor, vehicle_id):
    tenant = current_tenant_id(required=False)
    if tenant is None:
        return True
    cursor.execute(f"""SELECT 1 FROM tracker.veiculos v WHERE v.VEICOD=%s
                        AND {binding_exists('tracker', 'device_id', 'v.VEI_DEVICE_ID')}""",
                   (vehicle_id, tenant))
    return cursor.fetchone() is not None


@app.route('/api/positions/history/<int:vehicle_id>', methods=['GET'])
def get_position_history(vehicle_id):
    """Busca todo o histórico de posições para um veículo específico."""
    try:
        with mysql.connector.connect(**DB_CONFIG) as conn:
            with conn.cursor(dictionary=True) as cursor:
                if not _tracker_position_visible(cursor, vehicle_id):
                    return jsonify({'code': 'VEHICLE_NOT_FOUND'}), 404
                # Suporte a limite opcional de pontos mais recentes (default 100)
                try:
                    limit = int(request.args.get('limit', '100'))
                    limit = max(1, min(limit, 1000))
                except ValueError:
                    limit = 100

                # Busca últimos N pontos em ordem cronológica ASC
                query = f"""
                    SELECT latitude, longitude, DATAHORA, velocidade_kmh FROM (
                        SELECT 
                            ST_Y(LOCLATLONG) as latitude, 
                            ST_X(LOCLATLONG) as longitude,
                            DATAHORA, 
                            VELATU as velocidade_kmh
                        FROM 
                            localizacao
                        WHERE FK_VEICOD = %s
                        ORDER BY DATAHORA DESC
                        LIMIT {limit}
                    ) t
                    ORDER BY DATAHORA ASC;
                """
                cursor.execute(query, (vehicle_id,))
                history = cursor.fetchall()
                return jsonify(format_results(history))
    except mysql.connector.Error as err:
        return jsonify({"erro": f"Erro de banco de dados: {err}"}), 500

@app.route('/api/positions/latest/<int:vehicle_id>', methods=['GET'])
def get_latest_for_vehicle(vehicle_id):
    """Busca a última posição para um veículo específico."""
    try:
        with mysql.connector.connect(**DB_CONFIG) as conn:
            with conn.cursor(dictionary=True) as cursor:
                if not _tracker_position_visible(cursor, vehicle_id):
                    return jsonify({'code': 'VEHICLE_NOT_FOUND'}), 404
                query = """
                    SELECT 
                        ST_Y(LOCLATLONG) as latitude, 
                        ST_X(LOCLATLONG) as longitude,
                        DATAHORA, 
                        VELATU as velocidade_kmh
                    FROM 
                        localizacao
                    WHERE FK_VEICOD = %s
                    ORDER BY DATAHORA DESC
                    LIMIT 1;
                """
                cursor.execute(query, (vehicle_id,))
                latest = cursor.fetchone()
                if latest:
                    # A função format_results espera uma lista
                    return jsonify(format_results([latest])[0])
                return jsonify(None) # Retorna nulo se não houver histórico
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar última posição: {e}"}), 500

@app.route('/api/positions/updates/<int:vehicle_id>', methods=['GET'])
def get_position_updates(vehicle_id):
    """Busca novas posições para um veículo desde um certo timestamp."""
    since_timestamp = request.args.get('since')
    if not since_timestamp:
        return jsonify({"erro": "Parâmetro 'since' é obrigatório"}), 400

    try:
        with mysql.connector.connect(**DB_CONFIG) as conn:
            with conn.cursor(dictionary=True) as cursor:
                if not _tracker_position_visible(cursor, vehicle_id):
                    return jsonify({'code': 'VEHICLE_NOT_FOUND'}), 404
                query = """
                    SELECT 
                        ST_Y(LOCLATLONG) as latitude, 
                        ST_X(LOCLATLONG) as longitude,
                        DATAHORA, 
                        VELATU as velocidade_kmh
                    FROM 
                        localizacao
                    WHERE FK_VEICOD = %s AND DATAHORA > %s
                    ORDER BY DATAHORA ASC;
                """
                cursor.execute(query, (vehicle_id, since_timestamp))
                updates = cursor.fetchall()
                return jsonify(format_results(updates))
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar atualizações: {e}"}), 500

# ============================================
# BEHAVIORAL ENDPOINTS (DataDrivr Integration)
# ============================================
from . import behavioral_engine

# ============================================
# DIRIJABEM REPLAY ENDPOINTS
# ============================================
from .dirijabem_api import dirijabem_bp
app.register_blueprint(dirijabem_bp)

# ============================================
# AI MONITOR ENDPOINTS (DataDrivr Integration)
# ============================================
from .monitor_api import monitor_bp
app.register_blueprint(monitor_bp)

# ============================================
# UNIFIED API (Tracker + Dirijabem Integration)
# ============================================
from .unified_api import unified_bp
app.register_blueprint(unified_bp)

# ============================================
# VERSIONED VEHICLE IDENTITY API
# ============================================
from .vehicle_api import vehicle_bp
app.register_blueprint(vehicle_bp)

# ============================================
# INCIDENT API
# ============================================
from .incident_api import incident_bp
app.register_blueprint(incident_bp)

# ============================================
# OPERATIONAL GEOFENCE API
# ============================================
from .geofence_api import geofence_bp
app.register_blueprint(geofence_bp)

# ============================================
# RUNTIME ENVIRONMENT API
# ============================================
from .runtime_api import runtime_bp
app.register_blueprint(runtime_bp)

# ============================================
# VERSIONED DEVICE CAPABILITY CATALOG
# ============================================
from .capability_api import capability_bp
app.register_blueprint(capability_bp)

from .detector_policy_api import detector_policy_bp
app.register_blueprint(detector_policy_bp)

from .sensor_api import sensor_bp
app.register_blueprint(sensor_bp)

from .security_state_api import security_state_bp
app.register_blueprint(security_state_bp)

from .device_command_api import device_command_bp
app.register_blueprint(device_command_bp)

from .agent_config_api import agent_config_bp
app.register_blueprint(agent_config_bp)
from .agent_control_api import agent_control_bp
app.register_blueprint(agent_control_bp)
from .internal_notification_api import notification_bp
app.register_blueprint(notification_bp)
from .message_event_api import message_event_bp
app.register_blueprint(message_event_bp)
from .route_api import route_bp
app.register_blueprint(route_bp)
from .analytics_api import analytics_bp
app.register_blueprint(analytics_bp)
from .report_api import report_bp
app.register_blueprint(report_bp)
from .report_export_api import export_bp
app.register_blueprint(export_bp)
from .auth_api import auth_bp
app.register_blueprint(auth_bp)
from .audit_api import audit_bp
app.register_blueprint(audit_bp)
from .health_api import health_bp
app.register_blueprint(health_bp)

from .observability import install_observability, metrics_response

@app.get('/api/metrics')
def operations_metrics_endpoint():
    return metrics_response()

@app.get('/api/health/live')
def health_live():
    return jsonify({'status': 'live'})

from .auth_middleware import install_authentication
install_authentication(app)
install_observability(app)

from .agent_run_api import agent_run_bp
app.register_blueprint(agent_run_bp)

@app.route('/api/fleet/scores', methods=['GET'])
def get_fleet_scores():
    """
    Retorna scores comportamentais de todos os veículos

    Response:
    {
        "SIM-1000": 94.2,
        "SIM-1001": 42.3,
        ...
    }
    """
    try:
        scores = behavioral_engine.get_all_scores(tracker_devices_for_request())
        return jsonify(scores)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar scores: {e}"}), 500


@app.route('/api/fleet/events', methods=['GET'])
def get_fleet_events():
    """
    Retorna eventos comportamentais recentes

    Query params:
    - limit: número de eventos (default: 50)
    - device_id: filtrar por veículo (opcional)

    Response:
    [
        {
            "device_id": "SIM-1000",
            "type": "harsh_brake",
            "lat": -23.5505,
            "lon": -46.6333,
            "timestamp": "2026-01-27T14:35:22",
            "severity": "high",
            "icon": "🛑",
            ...
        },
        ...
    ]
    """
    try:
        limit = int(request.args.get('limit', 50))
        device_id = request.args.get('device_id')

        events = behavioral_engine.get_recent_events(limit=max(1, min(limit, 1000)), device_id=device_id,
                                                    device_ids=tracker_devices_for_request())
        return jsonify(events)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar eventos: {e}"}), 500


@app.route('/api/fleet/stats', methods=['GET'])
def get_fleet_stats():
    """
    Retorna estatísticas agregadas da frota

    Response:
    {
        "fleet_avg": 72.4,
        "total_vehicles": 10,
        "events_today": 143,
        "top3": [
            {"device_id": "SIM-1001", "score": 94.2},
            ...
        ],
        "bottom3": [
            {"device_id": "SIM-1008", "score": 42.3},
            ...
        ]
    }
    """
    try:
        stats = behavioral_engine.get_fleet_stats(device_ids=tracker_devices_for_request())
        return jsonify(stats)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar estatísticas: {e}"}), 500


@app.route('/api/vehicles/<device_id>/score', methods=['GET'])
def get_vehicle_score(device_id):
    """
    Retorna score de um veículo específico

    Response:
    {
        "device_id": "SIM-1000",
        "score": 85.3
    }
    """
    try:
        if not source_id_visible('tracker', device_id):
            return jsonify({'code': 'VEHICLE_NOT_FOUND'}), 404
        score = behavioral_engine.get_vehicle_score(device_id)
        return jsonify({
            "device_id": device_id,
            "score": score
        })
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar score: {e}"}), 500


if __name__ == '__main__':
    production = os.getenv('AITRACK_OPERATION_MODE', '').lower() == 'production'
    debug_enabled = (
        os.getenv('AITRACK_FLASK_DEBUG', 'false').lower() == 'true' and not production
    )
    app.run(
        host=os.getenv('AITRACK_BIND_HOST', '127.0.0.1'),
        port=int(os.getenv('AITRACK_API_PORT', '5009')),
        debug=debug_enabled,
    )
