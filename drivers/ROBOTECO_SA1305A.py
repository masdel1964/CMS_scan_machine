# -----------------------------------------------------------------------------
# Nome programma: ROBOTECO_SA1305A.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-26
# Creatore: MaxDel & AI
# Note: Rileva OFF tramite ping; gli altri stati sono ancora da implementare.
# -----------------------------------------------------------------------------
"""Driver ROBOTECO SA1305A: verifica raggiungibilità e stato iniziale."""
import math
import subprocess

from driver_runtime import default_state_id
from protocol_config import machine_connection_options


def read_state(machine, states):
    """Restituisce OFF se l'host non risponde al ping, altrimenti UNKNOWN.

    machine contiene protocol_code e connection_options preparati dal runtime;
    host e timeout provengono da queste opzioni. states è il catalogo SCN_state.
    Configurazioni o codici di stato mancanti e errori di esecuzione del ping
    sollevano un'eccezione, senza essere scambiati per macchina spenta.
    La lettura dei segnali macchina per gli altri stati è ancora da implementare.
    """
    unknown_id = default_state_id(states)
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
        # Nessuna risposta entro il limite previsto equivale a ping senza risposta.
        return _off_state_id(states)
    if result.returncode == 1:
        return _off_state_id(states)
    if result.returncode != 0:
        raise RuntimeError('Errore durante l’esecuzione del ping')
    return unknown_id


def _off_state_id(states):
    """Risolve OFF nel catalogo; assenza o duplicazione sono errori di configurazione."""
    matches = [state['id'] for state in states if state['code'] == 'OFF']
    if len(matches) != 1:
        raise ValueError('SCN_state deve contenere un unico stato con codice OFF')
    return matches[0]
