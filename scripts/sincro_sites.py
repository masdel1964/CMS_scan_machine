#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: sincro_sites.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-10
# Creatore: MaxDel & AI
# Note: Sincronizzazione incrementale degli stabilimenti da sites a SCN_sites.
# -----------------------------------------------------------------------------
"""Sincronizza gli stabilimenti del portale nell'anagrafica scanner.

Richiede psycopg 3 e python-dotenv. Connessioni configurate nel file .env del progetto.
Legge tutti gli stabilimenti e aggiorna solo le righe modificate.
"""
import argparse
import sys


# Supporta sia l’esecuzione diretta sia l’importazione come modulo del progetto.
if __package__:
    from .sync_database import connect as database_connect
else:
    from sync_database import connect as database_connect


# Campi sorgente: gli ID del portale rimangono le chiavi locali.
SOURCE_SQL = 'SELECT id, name, street, city, postal_code, latitude, longitude, is_headquarters, created_at, updated_at, province FROM public.sites ORDER BY id'
# DDL eseguito nella stessa transazione dei dati, per la predisposizione iniziale.
SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS public."SCN_sites" (
    id bigint PRIMARY KEY,
    name varchar(255) NOT NULL,
    street varchar(255) NOT NULL,
    city varchar(120) NOT NULL,
    postal_code varchar(10) NOT NULL,
    latitude numeric(10,7) NOT NULL,
    longitude numeric(10,7) NOT NULL,
    is_headquarters boolean NOT NULL DEFAULT false,
    created_at timestamp(0) without time zone,
    updated_at timestamp(0) without time zone,
    province varchar(100) NOT NULL DEFAULT '',
    synced_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
)
'''
# Il confronto IS DISTINCT FROM tratta correttamente NULL e non riscrive
# righe identiche: synced_at cambia solo per inserimenti o modifiche reali.
UPSERT_SQL = '''
INSERT INTO public."SCN_sites" (id, name, street, city, postal_code, latitude, longitude, is_headquarters, created_at, updated_at, province, synced_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    street = EXCLUDED.street,
    city = EXCLUDED.city,
    postal_code = EXCLUDED.postal_code,
    latitude = EXCLUDED.latitude,
    longitude = EXCLUDED.longitude,
    is_headquarters = EXCLUDED.is_headquarters,
    created_at = EXCLUDED.created_at,
    updated_at = EXCLUDED.updated_at,
    province = EXCLUDED.province,
    synced_at = CURRENT_TIMESTAMP
WHERE ("SCN_sites".name, "SCN_sites".street, "SCN_sites".city, "SCN_sites".postal_code, "SCN_sites".latitude, "SCN_sites".longitude, "SCN_sites".is_headquarters, "SCN_sites".created_at, "SCN_sites".updated_at, "SCN_sites".province)
IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.street, EXCLUDED.city, EXCLUDED.postal_code, EXCLUDED.latitude, EXCLUDED.longitude, EXCLUDED.is_headquarters, EXCLUDED.created_at, EXCLUDED.updated_at, EXCLUDED.province)
'''


def connect(database):
    """Apre la connessione richiesta tramite il modulo comune che legge il .env.
    Il nome applicazione permette di riconoscere questo sincronizzatore in PostgreSQL."""
    return database_connect(database, 'scan-machine-sync-sites')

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
            sites = cursor.fetchall()
    if dry_run:
        print(f"Anteprima: {len(sites)} stabilimenti nel portale. Nessuna scrittura.")
        return
    # DDL e aggiornamenti sono atomici; il lock serializza due sincronizzazioni.
    with connect("scanner") as destination:
        with destination.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(726310904515)")
            cursor.execute(SCHEMA_SQL)
            cursor.executemany(UPSERT_SQL, sites)
            # executemany somma solo gli inserimenti e gli aggiornamenti effettivi.
            changed = cursor.rowcount
    # sites non ha is_active: i record assenti dalla sorgente restano conservati.
    print(f"Letti {len(sites)} stabilimenti; inseriti o aggiornati {changed}; "
          f"invariati {len(sites) - changed}.")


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
