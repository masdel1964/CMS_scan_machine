#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: sincro_machines.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Sincronizzazione delle macchine collegate da portale a scanner, preservando i parametri locali.
# -----------------------------------------------------------------------------
"""Sincronizza le macchine collegate del portale nell'anagrafica scanner.

Richiede psycopg 3 e python-dotenv. Connessioni configurate nel file .env del progetto.
I parametri macchina sono compilati separatamente in SCN_work_unit e non
vengono sovrascritti dalla sincronizzazione. Nessuna macchina viene contattata.
"""
import argparse
import sys


# Supporta sia l’esecuzione diretta sia l’importazione come modulo del progetto.
if __package__:
    from .sync_database import connect as database_connect
else:
    from sync_database import connect as database_connect


# Campi sorgente: gli ID del portale rimangono le chiavi locali.
SOURCE_SQL = '''SELECT id, code, name, area_id FROM public."PRD_work_unit"
                WHERE is_connected IS TRUE ORDER BY id'''
# DDL iniziale: creare prima SCN_protocols; gli schemi precedenti richiedono
# scripts/migrate_machine_protocols.py, non vengono alterati dalla sincronizzazione.
SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS public."SCN_work_unit" (
    id bigint PRIMARY KEY,
    code varchar(50) NOT NULL,
    name varchar(150) NOT NULL,
    area_id bigint,
    is_connected boolean NOT NULL DEFAULT true,
    driver_name varchar(255),
    protocol_id integer REFERENCES public."SCN_protocols"(id) ON DELETE RESTRICT,
    connection_options jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(connection_options) = 'object'),
    synced_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE public."SCN_work_unit"
    ADD COLUMN IF NOT EXISTS driver_name varchar(255);
ALTER TABLE public."SCN_work_unit"
    ADD COLUMN IF NOT EXISTS area_id bigint;
'''
# Il confronto IS DISTINCT FROM tratta correttamente NULL e non riscrive
# righe identiche: synced_at cambia solo per inserimenti o modifiche reali.
UPSERT_SQL = '''
INSERT INTO public."SCN_work_unit" (id, code, name, area_id, is_connected, synced_at)
VALUES (%s, %s, %s, %s, true, CURRENT_TIMESTAMP)
ON CONFLICT (id) DO UPDATE SET
    code = EXCLUDED.code,
    name = EXCLUDED.name,
    area_id = EXCLUDED.area_id,
    is_connected = true,
    synced_at = CURRENT_TIMESTAMP
WHERE ("SCN_work_unit".code, "SCN_work_unit".name, "SCN_work_unit".area_id, "SCN_work_unit".is_connected)
      IS DISTINCT FROM (EXCLUDED.code, EXCLUDED.name, EXCLUDED.area_id, EXCLUDED.is_connected)
'''


def connect(database):
    """Apre la connessione richiesta tramite il modulo comune che legge il .env.
    Il nome applicazione permette di riconoscere questo sincronizzatore in PostgreSQL."""
    return database_connect(database, 'scan-machine-sync-machines')

def synchronize(dry_run=False):
    # Legge prima la sorgente: se fallisce, scanner non viene modificato.
    """Legge prima tutta la sorgente in sola lettura; --dry-run termina senza scrivere.
    La destinazione viene modificata in una sola transazione sotto lock dedicato.
    L’upsert mantiene gli ID e aggiorna soltanto le righe differenti, anche con NULL.
    Un errore annulla tutte le scritture del ciclo, senza lasciare aggiornamenti parziali."""
    with connect("portale") as source:
        with source.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(SOURCE_SQL)
            machines = cursor.fetchall()
    if dry_run:
        print(f"Anteprima: {len(machines)} macchine collegate nel portale. Nessuna scrittura.")
        return
    # DDL e aggiornamenti sono atomici; il lock serializza due sincronizzazioni.
    with connect("scanner") as destination:
        with destination.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(726310904512)")
            cursor.execute(SCHEMA_SQL)
            cursor.executemany(UPSERT_SQL, machines)
            # executemany somma solo gli inserimenti e gli aggiornamenti effettivi.
            changed = cursor.rowcount
            # Conserva lo storico dei record non più selezionati, disabilitandoli.
            # Una sorgente vuota disabilita tutti i record attualmente attivi.
            cursor.execute('''
                UPDATE public."SCN_work_unit"
                SET is_connected = false, synced_at = CURRENT_TIMESTAMP
                WHERE is_connected IS TRUE AND NOT (id = ANY(%s::bigint[]))
            ''', ([machine[0] for machine in machines],))
            disabled = cursor.rowcount
    print(f"Lette {len(machines)} macchine; inserite o aggiornate {changed}; "
          f"invariate {len(machines) - changed}; disabilitate {disabled}.")


def main():
    """Gestisce --dry-run, avvia la sincronizzazione e restituisce 0 oppure 1.
    Gli errori di connessione non espongono password o stringhe libpq nei messaggi."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Legge solo portale, senza creare o modificare tabelle")
    args = parser.parse_args()
    try:
        synchronize(args.dry_run)
    except ImportError:
        print('Dipendenza mancante: installare requirements.txt nell’ambiente Python.',
              file=sys.stderr)
        return 1
    except Exception as exc:
        # Le eccezioni del driver possono includere parametri riservati.
        state = getattr(exc, "sqlstate", None)
        detail = f" SQLSTATE={state}." if state else ""
        print(f"Sincronizzazione non riuscita ({type(exc).__name__}).{detail} "
              "Verificare configurazione, permessi e schema dei database.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
