# -----------------------------------------------------------------------------
# Nome programma: test_protocol_config.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-18
# Creatore: MaxDel & AI
# Note: Verifiche di migrazione, validazione, segreti e lettura OPC-UA senza hardware.
# -----------------------------------------------------------------------------
"""Test senza accessi al database o alle macchine; i valori segreti sono fittizi."""
from copy import deepcopy
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, patch

from protocol_config import validate_options, effective_options, redact_options, opc_ua_endpoint
from scripts.migrate_machine_protocols import migrate_options, upgrade_opc_catalog
from drivers import BLM_LS5


def catalog():
    """Legge le definizioni dallo script di seed, senza duplicare il catalogo nei test."""
    source = (Path(__file__).resolve().parents[1] / 'scripts/seed_protocol_opc_ua.sql').read_text()
    values = re.findall(r"'((?:[^']|'')*)'::jsonb", source)
    fields, defaults = (json.loads(value.replace("''", "'")) for value in values)
    return {'code': 'OPC_UA', 'fields': fields, 'defaults': defaults}


class ProtocolTests(unittest.TestCase):
    """Controlla input e conservazione dei dati, senza esporre valori nelle eccezioni."""

    def setUp(self):
        """Carica il profilo reale e predispone una macchina di esempio."""
        self.protocol = catalog()
        self.options = {'host': '10.6.0.24', 'port': 48020}

    def test_defaults_and_types(self):
        """I default completano solo chiavi mancanti; porta e timeout sono numerici."""
        original = deepcopy(self.options)
        value = validate_options(self.protocol, self.options)
        self.assertEqual(self.options, original)
        self.assertEqual(value['auth_mode'], 'anonymous')
        for key, invalid in [('port', '48020'), ('port', True), ('port', 65536),
                             ('timeout', 0), ('timeout', float('nan'))]:
            with self.subTest(key=key, invalid=invalid), self.assertRaises(ValueError):
                validate_options(self.protocol, {**self.options, key: invalid})
        self.assertIsNone(effective_options(self.protocol, {'port': None})['port'])

    def test_auth_and_security(self):
        """Campi obbligatori e combinazioni di sicurezza non consentono fallback impliciti."""
        with self.assertRaisesRegex(ValueError, 'username'):
            validate_options(self.protocol, {**self.options, 'auth_mode': 'username_password'})
        with self.assertRaisesRegex(ValueError, 'password'):
            validate_options(self.protocol, {**self.options, 'auth_mode': 'username_password', 'username': 'test'})
        with self.assertRaisesRegex(ValueError, 'user_certificate'):
            validate_options(self.protocol, {**self.options, 'auth_mode': 'certificate'})
        with self.assertRaisesRegex(ValueError, 'non compatibili'):
            validate_options(self.protocol, {**self.options, 'security_policy': 'Basic256Sha256'})
        with self.assertRaisesRegex(ValueError, 'client_certificate'):
            validate_options(self.protocol, {**self.options, 'security_mode': 'SignAndEncrypt',
                                              'security_policy': 'Basic256Sha256'})

    def test_endpoint_construction(self):
        """Conserva i percorsi degli endpoint e costruisce correttamente gli URL IPv6."""
        options = validate_options(self.protocol, {**self.options, 'endpoint_path': '/UA/Server'})
        self.assertEqual(opc_ua_endpoint(options), 'opc.tcp://10.6.0.24:48020/UA/Server')
        options = validate_options(self.protocol, {'host': '::1'})
        self.assertEqual(opc_ua_endpoint(options), 'opc.tcp://[::1]:4840')
        for changes in [{'host': 'opc.tcp://host'}, {'host': 'localhost:4840'},
                        {'host': '[::1]'}, {'endpoint_path': 'UA/Server'},
                        {'endpoint': 'opc.tcp://old:4840'}]:
            with self.assertRaises(ValueError):
                validate_options(self.protocol, {**self.options, **changes})

    def test_redaction(self):
        """I segreti, anche annidati o specifici del catalogo, non vengono mostrati."""
        options = {'password': 'dummy-secret', 'nested': [{'api_token': 'dummy-token'}],
                   'custom': 'dummy-custom', 'host': 'host', 'user_private_key': '/private/key'}
        result = redact_options(options, {'custom': {'is_secret': True}})
        self.assertNotIn('dummy-', json.dumps(result))
        self.assertEqual(result['host'], 'host')
        self.assertEqual(options['password'], 'dummy-secret')

    def test_migration_preserves_configuration(self):
        """La conversione conserva parametri, credenziali, chiavi aggiuntive e percorso."""
        row = {'host': '10.6.0.24', 'port': 48020, 'username': 'test',
               'endpoint': 'opc.tcp://10.6.0.24:48020/UA/Server', 'credential_ref': 'legacy',
               'connection_options': {'password': 'dummy-secret', 'custom': 42}}
        options = migrate_options(row, self.protocol['defaults'])
        self.assertEqual(options['endpoint_path'], '/UA/Server')
        self.assertEqual(options['password'], 'dummy-secret')
        self.assertEqual(options['credential_ref'], 'legacy')
        self.assertEqual(options['custom'], 42)
        self.assertEqual(options['auth_mode'], 'username_password')
        self.assertNotIn('endpoint', options)
        row['connection_options']['host'] = 'different'
        with self.assertRaisesRegex(ValueError, 'conflitto'):
            migrate_options(row, self.protocol['defaults'])

    def test_catalog_order_is_stable(self):
        """Il riordino JSONB non cambia display_order o i default a una nuova esecuzione."""
        fields, defaults = self.protocol['fields'], self.protocol['defaults']
        reordered = {key: fields[key] for key in sorted(fields)}
        upgraded_fields, upgraded_defaults = upgrade_opc_catalog(reordered, defaults)
        self.assertEqual(upgraded_fields, fields)
        self.assertEqual(upgraded_defaults, defaults)

    def test_blm_batch_and_cleanup(self):
        """Usa le credenziali JSON, risolve il namespace e chiude anche su qualità Bad."""
        from opcua import ua
        options = validate_options(self.protocol, {**self.options, 'auth_mode': 'username_password',
                                                  'username': 'test', 'password': 'dummy-secret'})
        machine = {'protocol_code': 'OPC_UA', 'connection_options': options}
        client = Mock()
        client.get_namespace_index.return_value = 7
        samples = [ua.DataValue(ua.Variant(value)) for value in (4, 0, 0)]
        client.uaclient.get_attributes.return_value = samples
        with patch('opcua.Client', return_value=client) as constructor:
            self.assertEqual(BLM_LS5.read_signals(machine), (4, 0, 0))
            constructor.assert_called_with('opc.tcp://10.6.0.24:48020', timeout=2)
            client.set_user.assert_called_with('test')
            client.set_password.assert_called_with('dummy-secret')
            client.get_namespace_index.assert_called_with('http://ewon.biz/Ewontags/')
            ids, attr = client.uaclient.get_attributes.call_args.args
            self.assertEqual([node.Identifier for node in ids],
                             ['MachineStatus(0)', 'MachineStatus(1)', 'NumOfAlarms'])
            self.assertTrue(all(node.NamespaceIndex == 7 for node in ids))
            self.assertEqual(attr, ua.AttributeIds.Value)
            samples[2].StatusCode = ua.StatusCode(ua.StatusCodes.BadNoData)
            with self.assertRaisesRegex(ValueError, 'NumOfAlarms'):
                BLM_LS5.read_signals(machine)
            self.assertEqual(client.disconnect.call_count, 2)

    def test_blm_certificates_and_connect_error(self):
        """Separa certificato utente e applicazione; gli errori chiudono la connessione."""
        options = validate_options(self.protocol, {**self.options, 'auth_mode': 'certificate',
            'user_certificate': '/user.der', 'user_private_key': '/user.pem',
            'security_mode': 'SignAndEncrypt', 'security_policy': 'Basic256Sha256',
            'client_certificate': '/client.der', 'client_private_key': '/client.pem',
            'server_certificate': '/server.der', 'application_uri': 'urn:test:scanner'})
        client = Mock()
        client.connect.side_effect = TimeoutError()
        with patch('opcua.Client', return_value=client), self.assertRaises(TimeoutError):
            BLM_LS5.read_signals({'protocol_code': 'OPC_UA', 'connection_options': options})
        client.load_client_certificate.assert_called_with('/user.der')
        client.load_private_key.assert_called_with('/user.pem')
        client.set_security.assert_called_once()
        self.assertEqual(client.application_uri, 'urn:test:scanner')
        client.disconnect.assert_called_once()

    def test_blm_state_table(self):
        """Verifica le righe della tabella, inclusa la precedenza degli allarmi per lo stato 3."""
        cases = [(0,0,0,'UNKNOWN'), (1,9,2,'OFF'), (2,2,9,'OFF'), (2,0,0,'IDLE'),
                 (2,1,1,'FAULT'), (3,1,5,'FAULT'), (3,2,5,'FAULT'), (3,0,2,'FAULT'),
                 (3,0,0,'IDLE'), (4,1,5,'IDLE'), (4,2,5,'RUNNING'), (5,0,4,'IDLE'),
                 (6,0,0,'FAULT'), (7,0,0,'SETUP'), (8,0,0,'MAINTENANCE'),
                 (9,0,0,'MAINTENANCE'), (10,0,0,'UNKNOWN')]
        for a,b,c,expected in cases:
            with self.subTest(signals=(a,b,c)):
                self.assertEqual(BLM_LS5.state_code(a,b,c), expected)


if __name__ == '__main__':
    unittest.main()
