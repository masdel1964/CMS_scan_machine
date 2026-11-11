# -----------------------------------------------------------------------------
# Nome programma: BLM_LS5.py
# Data creazione: 2026-11-09
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Lettura OPC-UA dei segnali BLM LS5 e mappatura sul catalogo stati.
# -----------------------------------------------------------------------------
"""Driver BLM LS5; nessuna connessione viene aperta all'importazione."""
import math

from driver_runtime import default_state_id
from protocol_config import opc_ua_endpoint, machine_connection_options


def state_code(status0, status1, alarms):
    """Restituisce il codice della tabella BLM per tre segnali interi non negativi.

    Valori malformati sollevano ValueError. Le righe sono applicate in ordine:
    per status0=3, status1=1/2 ha precedenza sugli allarmi. Combinazioni non
    definite (in particolare 3, altro, 0) restituiscono UNKNOWN.
    """
    if any(type(value) is not int or value < 0 for value in (status0, status1, alarms)):
        raise ValueError('I segnali BLM devono essere interi non negativi')
    if status0 == 0:
        return 'UNKNOWN'
    
    if status0 == 1:
        return 'OFF'
    
    if status0 == 2 and status1 == 2:
        return 'OFF'
    
    if status0 == 2 and status1 != 2 and alarms == 0:
        return 'IDLE'

    if status0 == 2 and status1 != 2 and alarms > 0:
        return 'FAULT'

    if status0 == 3 and status1 == 1:
        return 'IDLE'

    if status0 == 3 and status1 == 2:
        return 'IDLE'

    if status0 == 3 and alarms > 0:
        return 'FAULT'

    if status0 == 4 and status1 == 1:
        return 'IDLE'

    if status0 == 4 and status1 != 1:
        return 'RUNNING'

    if status0 == 5:
        return 'IDLE'

    if status0 == 6:
        return 'FAULT'

    if status0 == 7:
        return 'SETUP'

    if status0 == 8:
        return 'MAINTENANCE'

    if status0 == 9:
        return 'MAINTENANCE'

    if status0 > 9:
        return 'UNKNOWN'


def read_signals(machine):
    """Legge insieme i tre tag nel namespace Ewon, come nel registratore LS5.

    Risolve il namespace URI sul server a ogni connessione, senza fissarne l'indice.
    Host, porta, autenticazione e sicurezza sono nel JSONB connection_options.
    Il runtime deve fornire protocol_code e parametri già validati dal catalogo.
    Errori di configurazione, comunicazione o qualità si propagano al chiamante.
    """
    options = machine_connection_options(machine, expected_protocol='OPC_UA')
    tags = ('MachineStatus(0)', 'MachineStatus(1)', 'NumOfAlarms')
    timeout = options['timeout']
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Il timeout OPC-UA deve essere positivo e finito')
    endpoint = opc_ua_endpoint(options)
    # Il runtime applica default e validazione prima di invocare il driver.
    from opcua import Client, ua

    client = Client(endpoint, timeout=timeout)
    try:
        auth = options['auth_mode']
        if auth == 'username_password':
            client.set_user(options['username'])
            client.set_password(options['password'])
        elif auth == 'certificate':
            client.load_client_certificate(options['user_certificate'])
            client.load_private_key(options['user_private_key'])
        elif auth != 'anonymous':
            raise ValueError('Modalità autenticazione OPC-UA non supportata')
        if options.get('application_uri'):
            client.application_uri = options['application_uri']
        if options['security_mode'] != 'None':
            # Il profilo attuale ammette Basic256Sha256; nessun fallback non protetto.
            from opcua.crypto.security_policies import SecurityPolicyBasic256Sha256
            if options['security_policy'] != 'Basic256Sha256':
                raise ValueError('Politica di sicurezza OPC-UA non supportata')
            client.set_security(
                SecurityPolicyBasic256Sha256,
                options['client_certificate'], options['client_private_key'],
                server_certificate_path=options.get('server_certificate'),
                mode=getattr(ua.MessageSecurityMode, options['security_mode']))
        client.connect()
        # Il server assegna l'indice: il riferimento stabile è l'URI Ewon.
        namespace = client.get_namespace_index(
            options.get('namespace_uri') or 'http://ewon.biz/Ewontags/')
        node_ids = [ua.NodeId(tag, namespace) for tag in tags]
        samples = client.uaclient.get_attributes(node_ids, ua.AttributeIds.Value)
        if len(samples) != len(tags):
            raise ValueError('Risposta OPC-UA incompleta per i tag BLM')
        values = []
        for tag, sample in zip(tags, samples):
            # A differenza del registratore, una qualità non Good è un errore:
            # il runtime non deve registrarla come stato valido della macchina.
            if not sample.StatusCode.is_good():
                raise ValueError(f'Qualità OPC-UA non valida per {tag}: {sample.StatusCode.name}')
            values.append(sample.Value.Value)
        return tuple(values)
    finally:
        # Come nel registratore, tenta la chiusura anche su connessione fallita;
        # un errore di pulizia non deve nascondere quello originale di lettura.
        try:
            client.disconnect()
        except Exception:
            pass



def read_state(machine, states):
    """Legge la macchina e risolve il codice nel catalogo SCN_state ricevuto.

    UNKNOWN deve esistere una sola volta. Anche ogni codice selezionato deve
    essere univoco; cataloghi incompleti o ambigui sollevano ValueError.
    """
    default_state_id(states)
    code = state_code(*read_signals(machine))
    matches = [state['id'] for state in states if state['code'] == code]
    if len(matches) != 1:
        raise ValueError(f'SCN_state deve contenere un unico stato con codice {code}')
    return matches[0]
