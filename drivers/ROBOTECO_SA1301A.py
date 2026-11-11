# -----------------------------------------------------------------------------
# Nome programma: ROBOTECO_SA1301A.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Base del driver ROBOTECO_SA1301A: stato UNKNOWN finché la lettura hardware non sarà implementata.
# -----------------------------------------------------------------------------
"""Base del driver ROBOTECO SA1301A.

La comunicazione e la mappatura dei segnali sono ancora da implementare,
una volta definiti protocollo, parametri e segnali disponibili sulla macchina.
Nessuna connessione viene aperta all'importazione o nella base attuale.
"""
from driver_runtime import default_state_id


def read_state(machine, states):
    """Restituisce l’ID dello stato istantaneo a partire da macchina e catalogo stati.
    machine è la copia SCN_work_unit preparata dal runtime: protocol_id riferisce
    SCN_protocols, protocol_code identifica il protocollo e connection_options
    contiene tutti i parametri JSONB con default applicati e validazione eseguita.
    states è la lista dei record SCN_state. Non leggere vecchie colonne host,
    port, username o credenziali esterne: i parametri sono solo nel JSONB.
    Questa base non comunica ancora con l’hardware e restituisce sempre UNKNOWN,
    risolto per codice anziché tramite un ID fisso. Mancando UNKNOWN solleva ValueError.
    La futura comunicazione deve avere un timeout e mappare i segnali sugli stati forniti."""
    state_id = default_state_id(states)

    # TODO: usare machine['protocol_code'] e machine['connection_options']
    # per creare il client; applicare il timeout configurato nel JSONB.
    # Il runtime segnala configurazioni mancanti prima di chiamare questa base.
    # TODO: individuare uno stato alternativo e risolverne l'ID tramite states.
    # Non fissare gli ID nel codice: usare i codici presenti in SCN_state.

    return state_id
