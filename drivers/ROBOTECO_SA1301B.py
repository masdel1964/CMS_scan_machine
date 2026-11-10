# -----------------------------------------------------------------------------
# Nome programma: ROBOTECO_SA1301B.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-10
# Creatore: MaxDel & AI
# Note: Base del driver ROBOTECO_SA1301B: stato UNKNOWN finché la lettura hardware non sarà implementata.
# -----------------------------------------------------------------------------
"""Base del driver ROBOTECO SA1301B.

La comunicazione e la mappatura dei segnali sono ancora da implementare,
una volta definiti protocollo, parametri e segnali disponibili sulla macchina.
Nessuna connessione viene aperta all'importazione o nella base attuale.
"""
from driver_runtime import default_state_id


def read_state(machine, states):
    """Restituisce l’ID dello stato istantaneo a partire da macchina e catalogo stati.
    machine è il dizionario SCN_work_unit; states è la lista dei record SCN_state.
    Questa base non comunica ancora con l’hardware e restituisce sempre UNKNOWN,
    risolto per codice anziché tramite un ID fisso. Mancando UNKNOWN solleva ValueError.
    La futura comunicazione deve avere un timeout e mappare i segnali sugli stati forniti."""
    state_id = default_state_id(states)

    # TODO: leggere i segnali tramite il protocollo della macchina, con timeout.
    # TODO: individuare uno stato alternativo e risolverne l'ID tramite states.
    # Non fissare gli ID nel codice: usare i codici presenti in SCN_state.

    return state_id
