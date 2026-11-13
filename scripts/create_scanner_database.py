#!/usr/bin/env python3
# Nome programma: create_scanner_database.py
# Data creazione: 2026-11-13
# Data ultima modifica: 2026-11-13
# Creatore: MaxDel & AI
# Note: Creazione dello scanner con sei tabelle e dati iniziali di protocolli e stati.
"""Crea il database configurato in SCANNER_DB_NAME e lo schema completo con protocolli e stati precaricati."""
import argparse
from pathlib import Path
import sys

if __package__:
    from .sync_database import database_options
    from .sincro_sites import SCHEMA_SQL as SITES_SQL
    from .sincro_areas import SCHEMA_SQL as AREAS_SQL
    from .sincro_states import SCHEMA_SQL as STATES_SQL
    from .sincro_machines import SCHEMA_SQL as MACHINES_SQL
else:
    from sync_database import database_options
    from sincro_sites import SCHEMA_SQL as SITES_SQL
    from sincro_areas import SCHEMA_SQL as AREAS_SQL
    from sincro_states import SCHEMA_SQL as STATES_SQL
    from sincro_machines import SCHEMA_SQL as MACHINES_SQL

DIRECTORY = Path(__file__).resolve().parent
TABLES = ('SCN_protocols', 'SCN_sites', 'SCN_area', 'SCN_state',
          'SCN_work_unit', 'SCN_work_unit_state')


def schema_statements():
    """Restituisce il DDL canonico in ordine di dipendenza, senza transazioni interne.
    Riusa le definizioni dei sincronizzatori e dei file SQL per evitare divergenze.
    Include la copia di protocolli e stati del 2026-11-13.
    La transazione unica viene aperta da initialize, non dai singoli file SQL.
    """
    history = (DIRECTORY / 'create_work_unit_state.sql').read_text(encoding='utf-8')
    history = '\n'.join(line for line in history.splitlines()
                        if line.strip().upper() not in ('BEGIN;', 'COMMIT;'))
    return (
        (DIRECTORY / 'create_protocols.sql').read_text(encoding='utf-8'),
        SITES_SQL, AREAS_SQL, STATES_SQL, MACHINES_SQL,
        'CREATE INDEX scn_work_unit_protocol_id_index '
        'ON public."SCN_work_unit" (protocol_id)',
        history,
        (DIRECTORY / 'seed_scanner_initial_data.sql').read_text(encoding='utf-8'),
    )


def initialize(maintenance_database):
    """Crea il database se assente, le tabelle e i dati iniziali in una transazione.
    Usa soltanto configurazione scanner dal modulo condiviso. L'utente configurato
    deve esistere e avere CREATEDB se il database manca, oltre ai permessi DDL e
    per btree_gist. Non crea ruoli né importa dati o protocolli dal portale.
    CREATE DATABASE richiede autocommit: se il DDL fallisce, un database appena
    creato resta presente, ma la transazione annulla tutte le nuove tabelle.
    Una tabella scanner preesistente interrompe l'operazione senza alterarla.
    """
    import psycopg
    from psycopg import sql

    options = database_options('scanner', 'create-scanner-database')
    target = options['dbname']
    if target == maintenance_database:
        raise ValueError('Il database di manutenzione deve essere diverso dalla destinazione')
    # Legge e prepara il DDL prima di qualsiasi scrittura sul server.
    statements = schema_statements()
    maintenance_options = {**options, 'dbname': maintenance_database}
    with psycopg.connect(**maintenance_options, autocommit=True) as connection:
        exists = connection.execute('SELECT 1 FROM pg_database WHERE datname = %s',
                                    (target,)).fetchone()
        if not exists:
            # Identifier gestisce anche nomi configurati con caratteri speciali.
            try:
                connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(target)))
            except psycopg.errors.DuplicateDatabase:
                # Un altro processo potrebbe averlo creato dopo il controllo.
                pass
            else:
                print('Database creato; preparazione delle tabelle.', flush=True)
    with psycopg.connect(**options) as connection:
        connection.execute("SET LOCAL lock_timeout = '5s'")
        connection.execute('SELECT pg_advisory_xact_lock(726310904517)')
        existing = connection.execute(
            'SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace '
            "WHERE n.nspname = 'public' AND c.relname = ANY(%s)",
            (list(TABLES),)).fetchone()
        if existing:
            raise ValueError('Sono già presenti oggetti scanner: creazione interrotta')
        for statement in statements:
            connection.execute(statement)
    print('Schema creato: sei tabelle pronte, protocolli e stati precaricati.')


def main():
    """Gestisce la CLI e gli errori senza stampare credenziali o dettagli SQL riservati."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maintenance-db', default='postgres',
                        help='Database esistente per CREATE DATABASE (default: postgres)')
    args = parser.parse_args()
    try:
        initialize(args.maintenance_db)
    except Exception as exc:
        state = getattr(exc, 'sqlstate', None)
        detail = f' SQLSTATE={state}.' if state else ''
        print(f'Creazione non riuscita ({type(exc).__name__}).{detail} '
              'Verificare dipendenze, configurazione, permessi e assenza di tabelle scanner. '
              'Se appena creato, il database resta presente; il DDL delle tabelle è annullato.',
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
