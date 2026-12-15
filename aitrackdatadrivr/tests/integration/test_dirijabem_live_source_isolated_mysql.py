"""Garante que o mapa do celular nunca usa viagens do simulador como fallback."""

from datetime import datetime, timedelta

from test_r7_operational_rehearsal import r7, Session, _register_vehicle


def test_phone_source_ignores_newer_simulated_trip_and_marks_old_telemetry(r7):
    db, app, password = r7
    driver = _register_vehicle(db, 'dirijabem', 600)
    only_simulated = _register_vehicle(db, 'dirijabem', 601)
    now = datetime.now().replace(microsecond=0)
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute("""INSERT INTO dirijabem.viagem(CODUSU,DATAHORINI,DATAHORFIN,PLACA)
            VALUES(%s,%s,%s,'PHONE600')""", (driver, now-timedelta(hours=1), now))
        phone_trip = cursor.lastrowid
        cursor.execute("""INSERT INTO dirijabem.localizacaodados(CODVIA,DATAHORA,coords,VELATU)
            VALUES(%s,%s,POINT(-38.07,-12.65),30)""", (phone_trip, now))
        cursor.execute("""INSERT INTO dirijabem.viagem(CODUSU,DATAHORINI,DATAHORFIN,PLACA)
            VALUES(%s,%s,'1900-01-01','SIM-D600')""", (driver, now))
        simulated_trip = cursor.lastrowid
        cursor.execute("""INSERT INTO dirijabem.localizacaodados(CODVIA,DATAHORA,coords,VELATU)
            VALUES(%s,%s,POINT(-43.91,-19.94),40)""", (simulated_trip, now))
        cursor.execute("""INSERT INTO dirijabem.viagem(CODUSU,DATAHORINI,DATAHORFIN,PLACA)
            VALUES(%s,%s,'1900-01-01','SIM-D601')""", (only_simulated, now))
        cursor.execute("""INSERT INTO dirijabem.localizacaodados(CODVIA,DATAHORA,coords,VELATU)
            VALUES(%s,%s,POINT(-43.91,-19.94),40)""", (cursor.lastrowid, now))
        conn.commit()
    operator = Session(app, 'supervisor', password)
    point = operator.get(f'/api/dirijabem/user/{driver}/position')
    assert point['codvia'] == phone_trip and point['lat'] == -12.65 and point['lon'] == -38.07
    assert point['source_kind'] == 'live' and point['is_recent']
    assert operator.get(f'/api/dirijabem/user/{driver}/last-point')['codvia'] == phone_trip
    assert all(row['codvia'] == phone_trip for row in operator.get(f'/api/dirijabem/user/{driver}/route'))
    simulated = operator.get(f'/api/dirijabem/user/{driver}/position?source=simulation')
    assert simulated['codvia'] == simulated_trip and simulated['source_kind'] == 'simulation'
    for marker in ('REPLAY', 'SYNTHETIC'):
        with db.connect() as conn, conn.cursor() as cursor:
            cursor.execute("""INSERT INTO dirijabem.viagem(CODUSU,DATAHORINI,DATAHORFIN,PLACA)
                VALUES(%s,%s,'1900-01-01',%s)""", (driver, now, marker))
            generated_trip = cursor.lastrowid
            cursor.execute("""INSERT INTO dirijabem.localizacaodados(CODVIA,DATAHORA,coords,VELATU)
                VALUES(%s,%s,POINT(-43.91,-19.94),40)""", (generated_trip, now))
            conn.commit()
        assert operator.get(f'/api/dirijabem/user/{driver}/position')['codvia'] == phone_trip
        assert operator.get(f'/api/dirijabem/user/{driver}/position?source=simulation')['codvia'] == generated_trip
    operator.get(f'/api/dirijabem/user/{only_simulated}/position', 404)
    assert operator.get(f'/api/dirijabem/user/{only_simulated}/last-point') is None
    assert operator.get(f'/api/dirijabem/user/{only_simulated}/route') == []
    operator.get(f'/api/dirijabem/user/{driver}/position?source=other', 400)
    from server.auth_service import create_user
    create_user('live-admin@homologacao.invalid', 'Administrador de teste', password, 'ensaio', 'platform_admin')
    admin = Session(app, 'live-admin', password)
    admin.post(f'/api/dirijabem/user/{driver}/start', {}, 409)
    admin.post(f'/api/dirijabem/user/{driver}/start-synthetic', {}, 409)
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute('UPDATE dirijabem.localizacaodados SET DATAHORA=%s WHERE CODVIA=%s',
                       (now-timedelta(minutes=10), phone_trip))
        conn.commit()
    stale = operator.get(f'/api/dirijabem/user/{driver}/position')
    assert stale['codvia'] == phone_trip and not stale['is_recent'] and stale['age_seconds'] >= 600
