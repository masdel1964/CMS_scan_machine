# -----------------------------------------------------------------------------
# Nome programma: driver_runtime.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Caricamento dei driver e validazione degli stati, con UNKNOWN come valore predefinito.
# -----------------------------------------------------------------------------
"""Contratto dei driver macchina e validazione dello stato istantaneo."""
import importlib.util
from pathlib import Path
from protocol_config import prepare_machine
import re

DRIVERS_DIR = Path(__file__).resolve().parent / 'drivers'


def driver_path(name):
    """Valida il nome semplice di un file Python e la sua presenza nella cartella drivers.
    Rifiuta percorsi esterni e collegamenti simbolici che escono dalla directory prevista."""
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*\.py', name):
        raise ValueError('Il driver deve essere un nome di file Python, ad esempio macchina.py')
    path = DRIVERS_DIR / name
    if not path.is_file() or path.resolve().parent != DRIVERS_DIR.resolve():
        raise ValueError('Driver non presente nella cartella drivers')
    return path


def available_drivers():
    """Elenca in ordine i file Python assegnabili alle macchine, senza importarli.
    I file che non rispettano i controlli di driver_path vengono esclusi."""
    names = []
    for path in sorted(DRIVERS_DIR.glob('*.py')):
        try:
            driver_path(path.name)
        except ValueError:
            continue
        names.append(path.name)
    return names


def default_state_id(states):
    """Risolve lo stato predefinito tramite il codice UNKNOWN presente nel catalogo.
    Richiede un solo risultato: l’assenza o la duplicazione è un errore di configurazione."""
    matches = [state['id'] for state in states if state['code'] == 'UNKNOWN']
    if len(matches) != 1:
        raise ValueError('SCN_state deve contenere un unico stato con codice UNKNOWN (stato sconosciuto)')
    return matches[0]


def resolve_state_id(state_id, states):
    """Accetta solo un ID intero presente nel catalogo; altrimenti restituisce UNKNOWN.
    I booleani vengono esclusi anche se in Python sono sottotipi di int."""
    unknown_id = default_state_id(states)
    valid_ids = {state['id'] for state in states}
    return state_id if type(state_id) is int and state_id in valid_ids else unknown_id


def read_machine_state(connection, machine):
    """Carica il driver indicato dalla macchina e legge il catalogo SCN_state.
    Carica e valida protocol_id/connection_options, poi verifica UNKNOWN e invoca
    read_state(machine, states). Un protocollo mancante è un errore di configurazione.
    Un risultato mancante o non valido usa UNKNOWN; gli errori del driver si propagano.
    Non scrive nel database e non interpreta errori di comunicazione come stato macchina."""
    from psycopg.rows import dict_row

    machine = prepare_machine(connection, machine)
    path = driver_path(machine.get('driver_name'))
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute('SELECT id, code, name, description, color, is_active '
                       'FROM public."SCN_state" ORDER BY id')
        states = cursor.fetchall()
    default_state_id(states)
    # Importa soltanto il file validato: il driver viene eseguito su richiesta.
    spec = importlib.util.spec_from_file_location(f'machine_driver_{path.stem}', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    reader = getattr(module, 'read_state', None)
    if not callable(reader):
        raise ValueError('Il driver deve definire read_state(machine, states)')
    # Il driver riceve una copia, il codice protocollo e le opzioni con i default.
    state_id = reader(dict(machine), states)
    return resolve_state_id(state_id, states)
