#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: scan_machines_clean.py
# Data creazione: 2026-11-10 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Svuotamento dello storico scanner, consentito soltanto quando la scansione è ferma.
# -----------------------------------------------------------------------------
"""Svuota scanner.SCN_work_unit_state conservando struttura e sequenza ID."""
import sys

from scripts.sync_database import connect as database_connect
from scan_machines_start import LOCK_ID

TABLE = 'public."SCN_work_unit_state"'


def clean(connection):
    """Svuota lo storico in una transazione soltanto nel database scanner.
    Condivide il lock con il ciclo di lettura, quindi rifiuta la pulizia a scanner attivo.
    TRUNCATE conserva la sequenza degli ID e non propaga cancellazioni con CASCADE."""
    if connection.info.dbname != 'scanner':
        raise ValueError('La pulizia è consentita soltanto nel database scanner')
    with connection.transaction():
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_try_advisory_xact_lock(%s)', (LOCK_ID,))
            if not cursor.fetchone()[0]:
                raise ValueError('Scanner attivo: fermarlo con /home/master/stop prima della pulizia')
            # Evita attese indefinite se altre sessioni trattengono lock sulla tabella.
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            # Nessun CASCADE: eventuali tabelle dipendenti non vengono svuotate.
            cursor.execute(f'TRUNCATE TABLE {TABLE} CONTINUE IDENTITY')


def main():
    """Apre la connessione condivisa, esegue la pulizia e conferma dopo il commit.
    Restituisce 0 per successo, 1 per errore, senza stampare dettagli riservati."""
    try:
        with database_connect('scanner', 'scan-machines-clean') as connection:
            clean(connection)
        print('Tabella scanner.SCN_work_unit_state svuotata.')
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
    except ImportError:
        print('Dipendenza mancante: installare le librerie di requirements.txt.', file=sys.stderr)
    except Exception as exc:
        # Evita dettagli del driver che potrebbero contenere credenziali.
        print(f'Pulizia non riuscita ({type(exc).__name__}): '
              'verificare connessione, permessi e disponibilità della tabella.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
