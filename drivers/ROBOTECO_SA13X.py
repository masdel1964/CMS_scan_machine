# -----------------------------------------------------------------------------
# Nome programma: ROBOTECO_SA13X.py
# Data creazione: 2026-11-26
# Data ultima modifica: 2026-11-26
# Creatore: MaxDel & AI
# Note: Rileva OFF tramite ping; gli altri stati sono ancora da implementare.
# -----------------------------------------------------------------------------
"""Driver comune ROBOTECO SA13X; nessuna comunicazione all'importazione."""
import math
import subprocess

from driver_runtime import default_state_id
from protocol_config import machine_connection_options


def state_code(reachable):
    """Traduce la raggiungibilità in OFF o UNKNOWN; rifiuta valori non booleani.

    Gli altri segnali macchina e le relative regole sono ancora da definire.
    """
    if type(reachable) is not bool:
        raise ValueError('La raggiungibilità deve essere un valore booleano')
    return 'UNKNOWN' if reachable else 'OFF'


def read_signals(machine):
    """Verifica il ping e restituisce una tupla con la raggiungibilità booleana.

    machine contiene protocol_code e connection_options preparati dal runtime;
    host e timeout provengono dalle opzioni. Una mancata risposta o il timeout
    indicano macchina non raggiungibile. Configurazioni non valide ed errori
    di esecuzione del ping si propagano senza essere interpretati come OFF.
    """
    options = machine_connection_options(machine)
    host = options.get('host')
    timeout = options.get('timeout')
    if not isinstance(host, str) or not host.strip() or host.startswith('-'):
        raise ValueError('Host ping non valido')
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout ping non valido')

    # Una sola richiesta e un limite anche sul processo impediscono blocchi del driver.
    try:
        result = subprocess.run(
            ['ping', '-n', '-c', '1', '-W', str(timeout), host],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=timeout + 1, check=False,
        )
    except subprocess.TimeoutExpired:
        return (False,)
    if result.returncode == 1:
        return (False,)
    if result.returncode != 0:
        raise RuntimeError('Errore durante l’esecuzione del ping')
    return (True,)


def read_state(machine, states):
    """Legge i segnali e risolve il codice nel catalogo SCN_state ricevuto.

    UNKNOWN e il codice selezionato devono essere presenti una sola volta;
    cataloghi incompleti o ambigui sollevano ValueError. Gli errori di lettura
    si propagano al chiamante.
    """
    default_state_id(states)
    code = state_code(*read_signals(machine))
    matches = [state['id'] for state in states if state['code'] == code]
    if len(matches) != 1:
        raise ValueError(f'SCN_state deve contenere un unico stato con codice {code}')
    return matches[0]
