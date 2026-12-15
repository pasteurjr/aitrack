import pytest
from unittest.mock import MagicMock
from dirijabem_continuous_simulator import DirijabemContinuousSimulator


def test_simulator_has_no_default_real_user_ids(monkeypatch):
    import dirijabem_continuous_simulator as simulator
    connect = MagicMock()
    monkeypatch.setattr(simulator.mysql.connector, 'connect', connect)
    with pytest.raises(ValueError, match='SIMULADO'):
        DirijabemContinuousSimulator()
    connect.assert_not_called()


def test_simulator_rejects_a_real_person_before_starting_drivers(monkeypatch):
    import dirijabem_continuous_simulator as simulator
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [{'CODUSU': 1, 'NOMUSU': 'Pessoa real'}]
    monkeypatch.setattr(simulator.mysql.connector, 'connect', lambda **kwargs: connection)
    with pytest.raises(ValueError, match='cadastros exclusivos'):
        DirijabemContinuousSimulator(num_drivers=1, user_ids=[1])
