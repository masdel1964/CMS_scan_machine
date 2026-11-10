#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: sincro_areas.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-10
# Creatore: MaxDel & AI
# Note: Sincronizzazione incrementale dei reparti e dello stabilimento associato da PRD_area a SCN_area.
# -----------------------------------------------------------------------------
"""Sincronizza i reparti del portale nell'anagrafica scanner.

Richiede psycopg 3 e python-dotenv. Connessioni configurate nel file .env del progetto.
Legge tutti i reparti e aggiorna solo le righe modificate.
"""
import argparse
import sys


# Supporta sia l’esecuzione diretta sia l’importazione come modulo del progetto.
if __package__:
    from .sync_database import connect as database_connect
else:
    from sync_database import connect as database_connect


# Campi sorgente: gli ID del portale rimangono le chiavi locali.
SOURCE_SQL = '''SELECT id, site_id, code, name, description, is_active,
                       created_at, updated_at
                FROM public."PRD_area" ORDER BY id'''
# DDL eseguito nella stessa transazione dei dati, per la predisposizione iniziale.
SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS public."SCN_area" (
    id bigint PRIMARY KEY,
    site_id bigint NOT NULL,
    code varchar(50) NOT NULL,
    name varchar(150) NOT NULL,
    description text,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz,
    updated_at timestamptz,
    synced_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
)
'''
# Il confronto IS DISTINCT FROM tratta correttamente NULL e non riscrive
# righe identiche: synced_at cambia solo per inserimenti o modifiche reali.
UPSERT_SQL = '''
INSERT INTO public."SCN_area"
    (id, site_id, code, name, description, is_active, created_at, updated_at, synced_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
ON CONFLICT (id) DO UPDATE SET
    site_id = EXCLUDED.site_id,
    code = EXCLUDED.code,
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    is_active = EXCLUDED.is_active,
    created_at = EXCLUDED.created_at,
    updated_at = EXCLUDED.updated_at,
    synced_at = CURRENT_TIMESTAMP
WHERE ("SCN_area".site_id, "SCN_area".code, "SCN_area".name, "SCN_area".description,
       "SCN_area".is_active,
       "SCN_area".created_at, "SCN_area".updated_at)
      IS DISTINCT FROM
      (EXCLUDED.site_id, EXCLUDED.code, EXCLUDED.name, EXCLUDED.description,
       EXCLUDED.is_active, EXCLUDED.created_at, EXCLUDED.updated_at)
'''


def connect(database):
    """Apre la connessione richiesta tramite il modulo comune che legge il .env.
    Il nome applicazione permette di riconoscere questo sincronizzatore in PostgreSQL."""
    return database_connect(database, 'scan-machine-sync-areas')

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
            areas = cursor.fetchall()
    if dry_run:
        print(f"Anteprima: {len(areas)} reparti nel portale. Nessuna scrittura.")
        return
    # DDL e aggiornamenti sono atomici; il lock serializza due sincronizzazioni.
    with connect("scanner") as destination:
        with destination.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(726310904514)")
            cursor.execute(SCHEMA_SQL)
            cursor.executemany(UPSERT_SQL, areas)
            # executemany somma solo gli inserimenti e gli aggiornamenti effettivi.
            changed = cursor.rowcount
            # Conserva lo storico dei record non più selezionati, disabilitandoli.
            # Una sorgente vuota disabilita tutti i record attualmente attivi.
            cursor.execute('''
                UPDATE public."SCN_area"
                SET is_active = false, synced_at = CURRENT_TIMESTAMP
                WHERE is_active IS TRUE AND NOT (id = ANY(%s::bigint[]))
            ''', ([area[0] for area in areas],))
            disabled = cursor.rowcount
    print(f"Letti {len(areas)} reparti; inseriti o aggiornati {changed}; "
          f"invariati {len(areas) - changed}; disabilitati {disabled}.")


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
