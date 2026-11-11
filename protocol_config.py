# -----------------------------------------------------------------------------
# Nome programma: protocol_config.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Caricamento, default, validazione e mascheratura dei parametri di protocollo.
# -----------------------------------------------------------------------------
"""Funzioni condivise; nessuna connessione o comunicazione all'importazione."""
from copy import deepcopy
import math
import ipaddress
import re


class ProtocolConfigurationError(ValueError):
    """Errore di configurazione con messaggio privo di valori riservati.

    Può essere riportato nei log; non usare questa classe per errori hardware
    o eccezioni della libreria OPC-UA, che potrebbero includere credenziali.
    """


def machine_connection_options(machine, expected_protocol=None):
    """Restituisce una copia dei parametri JSON preparati dal runtime.

    Verifica il codice protocollo e il contenitore; non legge colonne legacy o
    variabili d'ambiente. Non sostituisce la validazione del catalogo, effettuata
    dal runtime prima della chiamata al driver. Errori sollevano
    ProtocolConfigurationError senza includere valori della configurazione.
    """
    code = machine.get('protocol_code')
    if not isinstance(code, str) or not code.strip():
        raise ProtocolConfigurationError('Codice protocollo non preparato dal runtime')
    if expected_protocol is not None and code != expected_protocol:
        raise ProtocolConfigurationError('Protocollo non compatibile con il driver')
    options = machine.get('connection_options')
    if not isinstance(options, dict):
        raise ProtocolConfigurationError('connection_options deve essere un oggetto JSON')
    return deepcopy(options)


def prepare_machine(connection, machine):
    """Carica protocollo e default e valida una copia della macchina ricevuta.

    protocol_id deve identificare un protocollo attivo; l'assenza è un errore,
    anche per driver ancora predisposti. Non modifica input, database o storico.
    Restituisce protocol_code e connection_options pronti per tutti i driver.
    """
    result = deepcopy(machine)
    protocol_id = result.get('protocol_id')
    if type(protocol_id) is not int or protocol_id <= 0:
        raise ProtocolConfigurationError('Assegnare protocol_id alla macchina')
    protocol = load_protocol(connection, protocol_id)
    result['protocol_code'] = protocol['code']
    result['connection_options'] = validate_options(protocol, result.get('connection_options'))
    return result


def load_protocol(connection, protocol_id):
    """Legge un protocollo attivo per ID; assenza o disattivazione sono errori.
    Usa la connessione del chiamante e non apre transazioni autonome."""
    from psycopg.rows import dict_row
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute('SELECT * FROM public."SCN_protocols" WHERE id = %s', (protocol_id,))
        protocol = cursor.fetchone()
    if not protocol or not protocol['is_active']:
        raise ProtocolConfigurationError('Protocollo assente o disattivato')
    return protocol


def effective_options(protocol, options):
    """Unisce una copia dei default ai parametri espliciti, senza alterare gli input.
    Il JSON deve essere un oggetto; null espliciti non vengono sostituiti dai default."""
    if not isinstance(options, dict):
        raise ProtocolConfigurationError('connection_options deve essere un oggetto JSON')
    return {**deepcopy(protocol['defaults']), **deepcopy(options)}


def missing(value):
    """Riconosce null e stringhe vuote senza confondere zero e booleani."""
    return value is None or isinstance(value, str) and not value.strip()


def validate_options(protocol, options):
    """Applica default e regole del catalogo, restituendo i parametri normalizzati.
    Controlla tipi, obbligatorietà condizionale, enum e limiti; OPC_UA controlla
    anche host, percorso e combinazioni di sicurezza. Gli errori citano soltanto
    il nome del campo, mai il contenuto che potrebbe contenere una password.
    Chiavi aggiuntive sono conservate per le esigenze specifiche del driver.
    """
    result = effective_options(protocol, options)
    for key, spec in protocol['fields'].items():
        value = result.get(key)
        conditions = spec.get('required_when', {})
        conditional = bool(conditions) and all(
            (missing(result.get(name)) if expected is None else
             result.get(name) in expected if isinstance(expected, list) else
             result.get(name) == expected)
            for name, expected in conditions.items())
        if missing(value):
            if spec.get('required') or conditional:
                raise ProtocolConfigurationError(f'Parametro obbligatorio: {key}')
            continue
        kind = spec['type']
        valid = (isinstance(value, str) if kind in ('string', 'path', 'secret', 'select') else
                 type(value) is int if kind == 'integer' else
                 type(value) in (int, float) and math.isfinite(value) if kind == 'number' else
                 type(value) is bool if kind == 'boolean' else False)
        if not valid:
            raise ProtocolConfigurationError(f'Tipo non valido per {key}')
        if 'options' in spec and value not in spec['options']:
            raise ProtocolConfigurationError(f'Valore non ammesso per {key}')
        if any(rule in spec and not check(value, spec[rule]) for rule, check in (
            ('min', lambda a, b: a >= b), ('max', lambda a, b: a <= b),
            ('exclusive_min', lambda a, b: a > b))):
            raise ProtocolConfigurationError(f'Valore fuori limite per {key}')
    if protocol['code'] == 'OPC_UA':
        host = result['host']
        if not isinstance(host, str):
            raise ProtocolConfigurationError('host deve contenere soltanto IP o nome DNS, senza URL o porta')
        if ':' in host:
            try:
                ipaddress.IPv6Address(host)
            except ValueError:
                raise ProtocolConfigurationError('host IPv6 non valido; non includere porta o parentesi') from None
        elif not re.fullmatch(r'[A-Za-z0-9_.-]+', host):
            raise ProtocolConfigurationError('host deve contenere soltanto IP o nome DNS, senza URL o porta')
        path = result.get('endpoint_path') or ''
        if path and (not path.startswith('/') or any(c.isspace() for c in path)
                     or '?' in path or '#' in path):
            raise ProtocolConfigurationError('endpoint_path deve essere un percorso URL che inizia con /')
        mode, policy = result['security_mode'], result['security_policy']
        if (mode == 'None') != (policy == 'None'):
            raise ProtocolConfigurationError('security_mode e security_policy non compatibili')
        if 'endpoint' in result:
            raise ProtocolConfigurationError('Usare host, port ed endpoint_path al posto di endpoint')
        if 'security_string' in result:
            raise ProtocolConfigurationError('Usare i campi di sicurezza separati al posto di security_string')
    return result


def opc_ua_endpoint(options):
    """Costruisce opc.tcp da parametri validati, includendo percorso e IPv6."""
    host = options['host']
    if ':' in host:
        host = f'[{host}]'
    return f"opc.tcp://{host}:{options['port']}{options.get('endpoint_path') or ''}"


def redact_options(options, fields=None):
    """Copia e maschera ricorsivamente i segreti, anche per protocolli sconosciuti.
    Le chiavi is_secret del catalogo si aggiungono ai nomi sensibili comuni.
    Non modifica il JSON originale; null e stringhe vuote rimangono tali."""
    secrets = {key.lower() for key, spec in (fields or {}).items() if spec.get('is_secret')}
    def redact(value):
        """Visita oggetti e liste oscurando password, token, chiavi e riferimenti."""
        if isinstance(value, dict):
            return {key: ('***' if not missing(item) else item)
                    if key.lower() in secrets or any(part in key.lower() for part in (
                        'password', 'passwd', 'secret', 'token', 'private_key', 'credential', 'api_key'))
                    else redact(item) for key, item in value.items()}
        if isinstance(value, list):
            return [redact(item) for item in value]
        return value
    return redact(options)
