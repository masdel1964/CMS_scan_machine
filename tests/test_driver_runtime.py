# -----------------------------------------------------------------------------
# Nome programma: test_driver_runtime.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-18
# Creatore: MaxDel & AI
# Note: Contratto JSONB di tutti i driver e isolamento degli errori senza hardware.
# -----------------------------------------------------------------------------
"""Usa cataloghi e connessioni simulati: nessuna lettura hardware o scrittura reale."""
from copy import deepcopy
from contextlib import nullcontext
import unittest
from unittest.mock import Mock, patch

from driver_runtime import available_drivers, read_machine_state
from drivers import BLM_PIEGATUBI, driver_esempio
from protocol_config import prepare_machine, machine_connection_options, ProtocolConfigurationError
from scan_machines_start import scan_once
from test_protocol_config import catalog

STATES = [{'id': index + 101, 'code': code, 'is_active': True} for index, code in enumerate(
    ('UNKNOWN', 'OFF', 'IDLE', 'RUNNING', 'SETUP', 'FAULT', 'MAINTENANCE'))]


class RuntimeTests(unittest.TestCase):
    """Verifica che il percorso comune prepari i parametri prima di ogni driver."""

    def setUp(self):
        """Prepara catalogo e cursore simulati con stati non fissati nei driver."""
        self.protocol = {**catalog(), 'id': 1, 'is_active': True}
        self.connection = Mock()
        self.cursor = Mock()
        self.connection.cursor.return_value = nullcontext(self.cursor)
        self.cursor.fetchall.return_value = deepcopy(STATES)
        self.machine = {'id': 3, 'protocol_id': 1, 'connection_options': {'host': 'localhost', 'timeout': 11}}

    def test_missing_protocol_blocks_driver(self):
        """Una configurazione senza FK non può diventare UNKNOWN tramite un driver base."""
        for value in (None, True, '1', 0, -1):
            machine = {**self.machine, 'protocol_id': value, 'driver_name': 'JUARISTI.py'}
            with self.subTest(protocol=value), patch('driver_runtime.importlib.util.spec_from_file_location') as loader:
                with self.assertRaises(ProtocolConfigurationError):
                    read_machine_state(self.connection, machine)
                loader.assert_not_called()

    def test_prepare_preserves_input(self):
        """Default e copia della configurazione non alterano la riga letta dal database."""
        original = deepcopy(self.machine)
        with patch('protocol_config.load_protocol', return_value=self.protocol):
            result = prepare_machine(self.connection, self.machine)
        self.assertEqual(self.machine, original)
        self.assertEqual(result['protocol_code'], 'OPC_UA')
        self.assertEqual(result['connection_options']['timeout'], 11)
        self.assertEqual(result['connection_options']['port'], 4840)
        for bad in (None, [], 'json'):
            with patch('protocol_config.load_protocol', return_value=self.protocol), self.assertRaises(ProtocolConfigurationError):
                prepare_machine(self.connection, {**self.machine, 'connection_options': bad})

    def test_all_drivers_use_prepared_contract(self):
        """Importa ed esegue tutti i driver; i client OPC-UA BLM sono simulati."""
        from opcua import ua
        client = Mock()
        client.get_namespace_index.return_value = 7
        client.uaclient.get_attributes.return_value = [ua.DataValue(ua.Variant(v)) for v in (4, 0, 0)]
        for name in available_drivers():
            machine = {**self.machine, 'driver_name': name}
            with self.subTest(driver=name), patch('protocol_config.load_protocol', return_value=self.protocol), patch('opcua.Client', return_value=client):
                state = read_machine_state(self.connection, machine)
                self.assertEqual(state, 104 if name == 'BLM_LS5.py' else 101)
        self.assertEqual(client.connect.call_count, 2)
        self.assertEqual(client.disconnect.call_count, 2)

    def test_piegatubi_status_table(self):
        """Verifica tutte le righe della tabella e le combinazioni non definite."""
        expected = {0: 'UNKNOWN', 1: 'OFF', 2: 'FAULT', 3: 'IDLE',
                    5: 'IDLE', 6: 'FAULT', 7: 'SETUP', 8: 'SETUP',
                    9: 'MAINTENANCE', 10: 'UNKNOWN'}
        for status0, code in expected.items():
            for alarms in (0, 3):
                with self.subTest(status0=status0, alarms=alarms):
                    self.assertEqual(BLM_PIEGATUBI.state_code(status0, 0, alarms), code)
        for status1, code in ((0, 'UNKNOWN'), (1, 'SETUP'), (2, 'RUNNING'), (3, 'UNKNOWN')):
            for alarms in (0, 3):
                self.assertEqual(BLM_PIEGATUBI.state_code(4, status1, alarms), code)
        for signals in ((None, 0, 0), (0, -1, 0), (0, 0, True)):
            with self.assertRaises(ValueError):
                BLM_PIEGATUBI.state_code(*signals)

    def test_example_timeout_comes_from_json(self):
        """Il modello dei driver passa alla lettura il timeout della macchina."""
        machine = {**self.machine, 'protocol_code': 'OPC_UA'}
        with patch.object(driver_esempio, 'read_machine_signals', return_value={}) as reader:
            self.assertEqual(driver_esempio.read_state(machine, STATES), 101)
        reader.assert_called_once_with(machine, 11)

    def test_driver_accessor_rejects_legacy_fallback(self):
        """Nessuna ricostruzione da host/port nelle vecchie colonne della macchina."""
        with self.assertRaises(ProtocolConfigurationError):
            machine_connection_options({'host': 'localhost', 'port': 4840})
        with self.assertRaises(ProtocolConfigurationError):
            machine_connection_options({'protocol_code': 'MODBUS_TCP', 'connection_options': {}}, 'OPC_UA')

    def test_scan_reports_only_safe_configuration_details(self):
        """Gli errori non salvano osservazioni; i dettagli di libreria restano mascherati."""
        connection = Mock()
        connection.closed = connection.broken = False
        connection.transaction.side_effect = lambda: nullcontext()
        cursor = Mock()
        connection.cursor.side_effect = lambda **kwargs: nullcontext(cursor)
        cursor.fetchall.return_value = [{'id': 3}, {'id': 4}]
        with patch('scan_machines_start.read_machine_state', side_effect=[
            ProtocolConfigurationError('Parametro obbligatorio: password'), RuntimeError('dummy-secret')
        ]), patch('scan_machines_start.record_state') as record, self.assertLogs('scan_machines', level='ERROR') as logs:
            counts = scan_once(connection)
        record.assert_not_called()
        self.assertEqual(counts['errors'], 2)
        output = '\n'.join(logs.output)
        self.assertIn('Parametro obbligatorio: password', output)
        self.assertNotIn('dummy-secret', output)


if __name__ == '__main__':
    unittest.main()
