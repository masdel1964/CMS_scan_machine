#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: configure_machines.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-10
# Creatore: MaxDel & AI
# Note: Gestione dei parametri macchina, dei driver e delle opzioni di connessione in SCN_work_unit.
# -----------------------------------------------------------------------------
"""Visualizza e configura i parametri di connessione in SCN_work_unit."""
import argparse
import json
import sys

from driver_runtime import available_drivers, driver_path

from scripts.sync_database import connect as database_connect

TABLE = 'public."SCN_work_unit"'
# Elenco chiuso dei campi modificabili: protegge anagrafica e date di sincronizzazione.
FIELDS = ("driver_name", "protocol", "host", "port", "endpoint", "username", "credential_ref",
          "connection_options")


def connect():
    """Restituisce una connessione scanner usando il .env e le eventuali variabili di ambiente.
    La chiusura e il commit/rollback spettano al chiamante tramite il context manager."""
    return database_connect('scanner', 'scan-machine-configure')

def json_object(value):
    """Converte il testo CLI in un oggetto JSON destinato a connection_options.
    Array e scalari vengono rifiutati; gli errori sono esposti come errori argparse."""
    try:
        result = json.loads(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Le opzioni devono essere JSON valido") from exc
    if not isinstance(result, dict):
        raise argparse.ArgumentTypeError("Le opzioni devono essere un oggetto JSON")
    return result


def port_number(value):
    """Converte e valida una porta TCP/UDP compresa tra 1 e 65535.
    Un valore non valido interrompe il parsing prima di aprire il database."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("La porta deve essere un intero") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("La porta deve essere tra 1 e 65535")
    return port


def parser():
    """Definisce i comandi drivers, list, show e set, oltre alla verifica della connessione.
    SUPPRESS distingue i parametri omessi da quelli da aggiornare esplicitamente."""
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--check-db", action="store_true", help="Verifica la connessione")
    commands = result.add_subparsers(dest="command")
    commands.add_parser("drivers", help="Elenca i file driver disponibili")
    commands.add_parser("list", help="Elenca le macchine (comando predefinito)")
    show = commands.add_parser("show", help="Mostra i parametri di una macchina")
    show.add_argument("id", type=int)
    edit = commands.add_parser("set", help="Aggiunge o modifica i parametri di una macchina")
    edit.add_argument("id", type=int)
    for field in FIELDS:
        edit.add_argument("--" + field.replace("_", "-"),
                          type=port_number if field == "port" else
                          json_object if field == "connection_options" else str,
                          default=argparse.SUPPRESS)
    edit.add_argument("--clear", choices=FIELDS, nargs="+", default=[],
                      help="Svuota i campi indicati; connection_options diventa {}")
    return result


def changes_from_args(args):
    """Costruisce soltanto le modifiche esplicite e controlla assegnazioni incompatibili.
    --clear usa NULL per i campi ordinari e un oggetto vuoto per le opzioni JSON."""
    changes = {field: getattr(args, field) for field in FIELDS if hasattr(args, field)}
    overlap = set(changes).intersection(args.clear)
    if overlap:
        raise ValueError("Non assegnare e svuotare lo stesso campo")
    for field, value in changes.items():
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("Usare --clear per svuotare un campo")
            if field in ("protocol", "host") and len(value) > (50 if field == "protocol" else 255):
                raise ValueError(f"Valore troppo lungo per {field}")
    for field in args.clear:
        changes[field] = {} if field == "connection_options" else None
    if not changes:
        raise ValueError("Specificare almeno un parametro da modificare o --clear")
    return changes


def update_machine(connection, machine_id, changes):
    """Modifica soltanto i campi di connessione ammessi di una macchina esistente.
    Verifica il file driver, blocca la riga e confronta i valori anche in presenza di NULL.
    Restituisce True se aggiornato, False se invariato; non modifica l’anagrafica.
    Il chiamante deve gestire la transazione per rendere persistenti le modifiche."""
    from psycopg import sql
    from psycopg.types.json import Jsonb

    # Nomi di campo ammessi esplicitamente; valori sempre parametrizzati.
    if not changes or not set(changes).issubset(FIELDS):
        raise ValueError("Campi di connessione non validi")
    if changes.get("driver_name") is not None:
        driver_path(changes["driver_name"])
    names = list(changes)
    fields = sql.SQL(', ').join(sql.Identifier(name) for name in names)
    assignments = sql.SQL(', ').join(
        sql.SQL('{} = %s').format(sql.Identifier(name)) for name in names)
    placeholders = sql.SQL(', ').join(sql.Placeholder() for _ in names)
    # Jsonb serializza le opzioni senza concatenare testo non controllato nella query.
    values = [Jsonb(changes[name]) if name == 'connection_options' else changes[name]
              for name in names]
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT id FROM {TABLE} WHERE id = %s FOR UPDATE', (machine_id,))
        if cursor.fetchone() is None:
            raise ValueError(f"Macchina {machine_id} non trovata: sincronizzare prima l'anagrafica")
        # I valori sono parametrizzati; gli identificatori sono quelli della whitelist.
        statement = sql.SQL('UPDATE {} SET {} WHERE id = %s '
                            'AND ROW({}) IS DISTINCT FROM ROW({})').format(
                                sql.SQL(TABLE), assignments, fields, placeholders)
        cursor.execute(statement, values + [machine_id] + values)
        return cursor.rowcount == 1


def display(connection, machine_id=None):
    """Stampa in JSON l’elenco macchine oppure il dettaglio di un singolo ID.
    Il dettaglio comprende utente, riferimento credenziale e opzioni del driver."""
    from psycopg.rows import dict_row

    columns = 'id, code, name, is_connected, driver_name, protocol, host, port, endpoint'
    if machine_id is not None:
        columns += ', username, credential_ref, connection_options'
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(f'SELECT {columns} FROM {TABLE}' +
                       (' ORDER BY id' if machine_id is None else ' WHERE id = %s'),
                       () if machine_id is None else (machine_id,))
        rows = cursor.fetchall()
    if machine_id is not None and not rows:
        raise ValueError(f"Macchina {machine_id} non trovata")
    print(json.dumps(rows if machine_id is None else rows[0], ensure_ascii=False, indent=2))


def main(argv=None):
    """Interpreta i comandi e gestisce connessione, commit e messaggi di esito.
    Restituisce 0 per successo e 1 per errore; il comando drivers non accede al database."""
    arguments = parser()
    args = arguments.parse_args(argv)
    if args.check_db and args.command:
        arguments.error("Usare --check-db senza altri comandi")
    try:
        if args.command == "drivers":
            print(json.dumps(available_drivers(), ensure_ascii=False, indent=2))
            return 0
        changes = changes_from_args(args) if args.command == "set" else None
        with connect() as connection:
            if args.check_db:
                print(f"Connessione verificata al database {connection.info.dbname}.")
            elif args.command == "set":
                changed = update_machine(connection, args.id, changes)
            else:
                display(connection, args.id if args.command == "show" else None)
        if args.command == "set":
            print("Parametri aggiornati." if changed else "Parametri invariati.")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except ImportError:
        print('Dipendenza mancante: installare le librerie di requirements.txt.', file=sys.stderr)
        return 1
    except Exception as exc:
        # Non mostrare eccezioni del driver che potrebbero contenere credenziali.
        state = getattr(exc, 'sqlstate', None)
        print("Operazione non riuscita: verificare connessione, permessi e schema."
              + (f" SQLSTATE={state}." if state else ""), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
