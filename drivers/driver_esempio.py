# -----------------------------------------------------------------------------
# Nome programma: driver_esempio.py
# Data creazione: 2026-11-10
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Driver parametrico con una sezione per ogni stato del catalogo SCN_state.
# -----------------------------------------------------------------------------
"""Modello da completare con protocollo e segnali della macchina reale.

Il runtime legge SCN_state tramite la connessione condivisa del progetto e passa
il catalogo a read_state. Questo modulo non apre connessioni all'importazione.
Le regole seguenti sono esempi disabilitati, non una mappatura hardware operativa.
"""
from driver_runtime import default_state_id
from protocol_config import machine_connection_options


# AREA PARAMETRICA: chiavi uguali ai codici di SCN_state, mai agli ID.
# Ogni sezione contiene condizioni AND: devono risultare tutte vere.
# Sostituire i nomi simbolici con quelli restituiti da read_machine_signals e
# abilitare la sezione soltanto dopo aver verificato la logica sulla macchina.
# Un segnale assente non corrisponde mai, nemmeno quando si attende False.
STATE_RULES = {
    # SPENTA: richiede una conferma esplicita; un timeout non prova lo spegnimento.
    'OFF': {'enabled': False, 'conditions': {'power_on': False}},
    # ATTESA: macchina alimentata, senza ciclo, allarmi, setup o manutenzione.
    'IDLE': {'enabled': False, 'conditions': {
        'power_on': True, 'cycle_active': False, 'alarm_active': False,
        'setup_active': False, 'maintenance_active': False,
    }},
    # LAVORAZIONE: ciclo attivo e nessuna modalità alternativa o allarme.
    'RUNNING': {'enabled': False, 'conditions': {
        'power_on': True, 'cycle_active': True, 'alarm_active': False,
        'setup_active': False, 'maintenance_active': False,
    }},
    # ATTREZZAGGIO: modalità setup confermata, senza allarme o manutenzione.
    'SETUP': {'enabled': False, 'conditions': {
        'power_on': True, 'setup_active': True, 'alarm_active': False,
        'maintenance_active': False,
    }},
    # ALLARME: segnale di guasto esplicito, indipendente dal ciclo.
    'FAULT': {'enabled': False, 'conditions': {'alarm_active': True}},
    # MANUTENZIONE: modalità dedicata confermata e nessun allarme.
    'MAINTENANCE': {'enabled': False, 'conditions': {
        'maintenance_active': True, 'alarm_active': False,
    }},
    # SCONOSCIUTO: fallback automatico, senza condizioni hardware.
    'UNKNOWN': {'enabled': False, 'conditions': {}},
}


def build_state_sections(states):
    """Crea un dizionario per ogni record del catalogo, senza accessi al database.

    states contiene i record SCN_state forniti dal runtime. Restituisce sezioni
    con ID corrente, codice, nome, abilitazione e condizioni indipendenti.
    Codici vuoti o duplicati sollevano ValueError. Stati nuovi ricevono una
    sezione disabilitata; quelli rimossi non vengono valutati. Gli stati inattivi
    restano nel modello ma non possono essere selezionati tramite una regola.
    """
    sections = []
    codes = set()
    for state in states:
        code = state['code']
        if not isinstance(code, str) or not code or code in codes:
            raise ValueError('SCN_state contiene un codice vuoto o duplicato')
        codes.add(code)
        rule = STATE_RULES.get(code, {})
        sections.append({
            'id': state['id'], 'code': code, 'name': state.get('name', code),
            'enabled': (state.get('is_active', True) is True
                        and rule.get('enabled', False) is True),
            'conditions': dict(rule.get('conditions', {})),
        })
    return sections


def read_machine_signals(machine, timeout_seconds):
    """Punto da implementare per leggere una sola fotografia dei segnali macchina.

    machine è la configurazione SCN_work_unit; timeout_seconds è il limite da
    applicare al client del protocollo e alle sue operazioni di lettura.
    Restituire un dict di segnali normalizzati (booleani per le regole proposte).
    Propagare errori di connessione, timeout e risposte non valide, chiudendo le
    risorse del client anche in caso di errore. Non convertirli in stato OFF.
    Questa predisposizione restituisce un dict vuoto: nessun hardware è letto.
    """
    # TODO: creare il client per machine['protocol_code'] usando esclusivamente
    # i parametri di machine['connection_options'], già validati dal runtime.
    # TODO: applicare timeout_seconds, leggere e validare i segnali, chiudere il client.
    return {}


def section_matches(section, signals):
    """Valuta una sezione con condizioni AND su una fotografia dei segnali.

    Riceve sezione parametrica e dict segnali; restituisce bool, senza I/O.
    Sezione disabilitata, condizioni vuote o segnali mancanti non corrispondono.
    Il controllo del tipo evita di confondere booleani normalizzati con numeri
    o stringhe del protocollo. Per logiche OR, soglie o registri combinati,
    estendere qui la valutazione dopo aver definito la mappatura reale.
    """
    conditions = section['conditions']
    return section['enabled'] and bool(conditions) and all(
        signal in signals
        and type(signals[signal]) is type(expected)
        and signals[signal] == expected
        for signal, expected in conditions.items()
    )


def read_state(machine, states):
    """Legge i segnali una volta e restituisce l'ID dello stato corrispondente.

    machine contiene protocol_code e connection_options preparati dal runtime;
    il timeout proviene dal JSONB/default del protocollo, mai da un valore fisso.
    states è il catalogo corrente.
    Ogni record genera una sezione; UNKNOWN è il fallback obbligatorio quando
    nessuna regola corrisponde. Più corrispondenze sollevano ValueError: occorre
    rendere le condizioni non ambigue in base alla logica della macchina.
    Errori di lettura si propagano al runtime, senza mascherarli come UNKNOWN.
    Finché lettura e regole non sono configurate viene restituito UNKNOWN.
    """
    unknown_id = default_state_id(states)
    sections = build_state_sections(states)
    options = machine_connection_options(machine)
    signals = read_machine_signals(machine, options['timeout'])
    if not isinstance(signals, dict):
        raise ValueError('La lettura macchina deve restituire un dizionario di segnali')
    matches = [section for section in sections
               if section['code'] != 'UNKNOWN' and section_matches(section, signals)]
    if len(matches) > 1:
        raise ValueError('Segnali ambigui per gli stati: '
                         + ', '.join(section['code'] for section in matches))
    return matches[0]['id'] if matches else unknown_id
