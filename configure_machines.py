#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: configure_machines.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Configurazione macchina tramite catalogo protocolli e parametri JSONB con segreti mascherati.
# -----------------------------------------------------------------------------
"""Visualizza e configura i parametri di connessione in SCN_work_unit."""
import argparse
import json
import sys

from driver_runtime import available_drivers, driver_path
from protocol_config import load_protocol, validate_options, redact_options

from scripts.sync_database import connect as database_connect

TABLE = 'public."SCN_work_unit"'
# Elenco chiuso dei campi modificabili: protegge anagrafica e date di sincronizzazione.
FIELDS = ("driver_name", "protocol_id", "connection_options")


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


def parser():
    """Definisce i comandi protocols, drivers, list, show e set, oltre alla verifica della connessione.
    SUPPRESS distingue i parametri omessi da quelli da aggiornare esplicitamente."""
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--check-db", action="store_true", help="Verifica la connessione")
    commands = result.add_subparsers(dest="command")
    protocols = commands.add_parser("protocols", help="Elenca i protocolli o mostra campi e default")
    protocols.add_argument("selector", nargs="?", help="ID oppure codice, ad esempio OPC_UA")
    commands.add_parser("drivers", help="Elenca i file driver disponibili")
    commands.add_parser("list", help="Elenca le macchine (comando predefinito)")
    show = commands.add_parser("show", help="Mostra i parametri di una macchina")
    show.add_argument("id", type=int)
    edit = commands.add_parser("set", help="Aggiunge o modifica i parametri di una macchina")
    edit.add_argument("id", type=int)
    for field in FIELDS:
        edit.add_argument("--" + field.replace("_", "-"),
                          type=int if field == "protocol_id" else
                          json_object if field == "connection_options" else str,
                          default=argparse.SUPPRESS)
    edit.add_argument("--protocol", help="Codice del protocollo, alternativo a --protocol-id")
    edit.add_argument("--connection-options-file", help="Sostituisce le opzioni con il JSON di un file")
    edit.add_argument("--merge-options", type=json_object, default=argparse.SUPPRESS,
                      help="Aggiorna solo le chiavi JSON indicate, conservando le altre")
    edit.add_argument("--merge-options-file", help="Aggiorna solo le chiavi JSON presenti nel file")
    edit.add_argument("--clear", choices=FIELDS, nargs="+", default=[],
                      help="Svuota i campi indicati; connection_options diventa {}")
    return result


def changes_from_args(args):
    """Costruisce soltanto le modifiche esplicite e controlla assegnazioni incompatibili.
    --clear usa NULL per i campi ordinari e un oggetto vuoto per le opzioni JSON."""
    changes = {field: getattr(args, field) for field in FIELDS if hasattr(args, field)}
    if args.connection_options_file:
        from pathlib import Path
        if 'connection_options' in changes:
            raise ValueError('Usare connection-options oppure connection-options-file')
        try:
            changes['connection_options'] = json_object(Path(args.connection_options_file).read_text())
        except (OSError, argparse.ArgumentTypeError) as exc:
            raise ValueError('File opzioni non leggibile o JSON non valido') from exc
    if args.protocol is not None:
        if 'protocol_id' in changes or 'protocol_id' in args.clear:
            raise ValueError('Usare --protocol oppure --protocol-id, senza --clear protocol_id')
        if not args.protocol.strip():
            raise ValueError('Specificare un codice protocollo')
        changes['protocol_code'] = args.protocol
    if hasattr(args, 'merge_options') or args.merge_options_file:
        if 'connection_options' in changes or 'connection_options' in args.clear:
            raise ValueError('Usare sostituzione oppure aggiornamento parziale delle opzioni')
        if hasattr(args, 'merge_options') and args.merge_options_file:
            raise ValueError('Usare --merge-options oppure --merge-options-file')
        if args.merge_options_file:
            from pathlib import Path
            try:
                changes['options_patch'] = json_object(Path(args.merge_options_file).read_text())
            except (OSError, argparse.ArgumentTypeError) as exc:
                raise ValueError('File opzioni non leggibile o JSON non valido') from exc
        else:
            changes['options_patch'] = args.merge_options
    overlap = set(changes).intersection(args.clear)
    if overlap:
        raise ValueError("Non assegnare e svuotare lo stesso campo")
    for field, value in changes.items():
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("Usare --clear per svuotare un campo")
    for field in args.clear:
        changes[field] = {} if field == "connection_options" else None
    if not changes:
        raise ValueError("Specificare almeno un parametro da modificare o --clear")
    return changes


def update_machine(connection, machine_id, changes):
    """Modifica soltanto i campi di connessione ammessi di una macchina esistente.
    Verifica il file driver, blocca la riga e confronta i valori anche in presenza di NULL.
    Restituisce True se aggiornato, False se invariato; non modifica l’anagrafica.
    Accetta anche protocol_code e options_patch, risolti prima della query UPDATE.
    Il chiamante deve gestire la transazione per rendere persistenti le modifiche."""
    from psycopg import sql
    from psycopg.types.json import Jsonb

    # Nomi di campo ammessi esplicitamente; valori sempre parametrizzati.
    if not changes or not set(changes).issubset((*FIELDS, "protocol_code", "options_patch")):
        raise ValueError("Campi di connessione non validi")
    if changes.get("driver_name") is not None:
        driver_path(changes["driver_name"])
    # Blocca e legge la configurazione corrente prima di applicare default e regole.
    changes = dict(changes)
    if 'protocol_code' in changes:
        if 'protocol_id' in changes:
            raise ValueError('Specificare codice oppure ID protocollo')
        protocol = find_protocol(connection, changes.pop('protocol_code'))
        if not protocol['is_active']:
            raise ValueError('Protocollo disattivato')
        changes['protocol_id'] = protocol['id']
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT protocol_id, connection_options FROM {TABLE} WHERE id = %s FOR UPDATE',
                       (machine_id,))
        current = cursor.fetchone()
    if current is None:
        raise ValueError(f"Macchina {machine_id} non trovata: sincronizzare prima l'anagrafica")
    if 'options_patch' in changes:
        if 'connection_options' in changes:
            raise ValueError('Sostituzione e aggiornamento parziale non sono combinabili')
        patch = changes.pop('options_patch')
        if not isinstance(patch, dict):
            raise ValueError('Le opzioni da aggiornare devono essere un oggetto JSON')
        if changes.get('protocol_id', current[0]) != current[0]:
            raise ValueError('Per cambiare protocollo fornire le opzioni complete')
        # Unione superficiale sotto lock: null azzera una chiave, oggetti annidati
        # vengono sostituiti interamente; nessun valore mascherato è ricopiato.
        changes['connection_options'] = {**current[1], **patch}
    if 'protocol_id' in changes or 'connection_options' in changes:
        protocol_id = changes.get('protocol_id', current[0])
        options = changes.get('connection_options', current[1])
        if protocol_id is not None:
            protocol = load_protocol(connection, protocol_id)
            # Cambiando protocollo non riusare implicitamente le opzioni del precedente.
            if protocol_id != current[0] and 'connection_options' not in changes:
                options = {}
            changes['connection_options'] = validate_options(protocol, options)
        elif options:
            raise ValueError('Selezionare protocol_id prima di configurare i parametri')
    names = list(changes)
    fields = sql.SQL(', ').join(sql.Identifier(name) for name in names)
    assignments = sql.SQL(', ').join(
        sql.SQL('{} = %s').format(sql.Identifier(name)) for name in names)
    placeholders = sql.SQL(', ').join(sql.Placeholder() for _ in names)
    # Jsonb serializza le opzioni senza concatenare testo non controllato nella query.
    values = [Jsonb(changes[name]) if name == 'connection_options' else changes[name]
              for name in names]
    with connection.cursor() as cursor:
        # I valori sono parametrizzati; gli identificatori sono quelli della whitelist.
        statement = sql.SQL('UPDATE {} SET {} WHERE id = %s '
                            'AND ROW({}) IS DISTINCT FROM ROW({})').format(
                                sql.SQL(TABLE), assignments, fields, placeholders)
        cursor.execute(statement, values + [machine_id] + values)
        return cursor.rowcount == 1


def display(connection, machine_id=None):
    """Stampa in JSON l’elenco macchine oppure il dettaglio di un singolo ID.
    Il dettaglio comprende le opzioni JSON con tutti i segreti mascherati."""
    from psycopg.rows import dict_row

    columns = ('m.id, m.code, m.name, m.is_connected, m.driver_name, m.protocol_id, '
               'p.code AS protocol_code')
    if machine_id is not None:
        columns += ', m.connection_options, p.fields AS protocol_fields'
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(f'SELECT {columns} FROM {TABLE} m '
                       'LEFT JOIN public."SCN_protocols" p ON p.id = m.protocol_id' +
                       (' ORDER BY m.id' if machine_id is None else ' WHERE m.id = %s'),
                       () if machine_id is None else (machine_id,))
        rows = cursor.fetchall()
    if machine_id is not None and not rows:
        raise ValueError(f"Macchina {machine_id} non trovata")
    for row in rows:
        if 'connection_options' in row:
            row['connection_options'] = redact_options(row['connection_options'], row.pop('protocol_fields'))
    print(json.dumps(rows if machine_id is None else rows[0], ensure_ascii=False, indent=2))


def find_protocol(connection, selector):
    """Trova il protocollo per ID numerico o codice; non mostra valori riservati.
    Anche i protocolli disattivati sono consultabili per descriverne la struttura.
    L'abilitazione viene verificata separatamente prima di una configurazione."""
    from psycopg.rows import dict_row
    text = str(selector)
    column, value = ('id', int(text)) if text.isdecimal() else ('code', text)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(f'SELECT * FROM public."SCN_protocols" WHERE {column} = %s', (value,))
        protocol = cursor.fetchone()
    if protocol is None:
        raise ValueError('Protocollo non trovato nel catalogo')
    return protocol


def display_protocols(connection, selector=None):
    """Mostra il catalogo oppure campi, regole e default di un protocollo.
    I default riservati sono mascherati; non legge configurazioni delle macchine."""
    from psycopg.rows import dict_row
    if selector is not None:
        result = dict(find_protocol(connection, selector))
        result['defaults'] = redact_options(result['defaults'], result['fields'])
    else:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute('SELECT id, code, name, is_active FROM public."SCN_protocols" ORDER BY id')
            result = cursor.fetchall()
    print(json.dumps(result, ensure_ascii=False, indent=2))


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
            elif args.command == "protocols":
                display_protocols(connection, args.selector)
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
