#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: migrate_machine_protocols.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Migrazione atomica dei parametri macchina in JSONB con FK al catalogo protocolli.
# -----------------------------------------------------------------------------
"""Verifica e migra lo schema; senza --apply esegue tutte le operazioni in rollback."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
from urllib.parse import urlsplit

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.sync_database import connect

LEGACY = ('protocol', 'host', 'port', 'endpoint', 'username', 'credential_ref')


def upgrade_opc_catalog(fields, defaults):
    """Converte il profilo OPC_UA a host/port/path e storage tutto nel JSONB.
    Preserva gli altri campi e i default già configurati, rimuovendo solo endpoint."""
    fields, defaults = deepcopy(fields), deepcopy(defaults)
    fields.pop('endpoint', None)
    defaults.pop('endpoint', None)
    fields['host'].update(required=True, help_text='Indirizzo IP o nome DNS senza schema o porta.')
    fields['host'].pop('required_when', None)
    fields['port'].update(required=True, help_text='Porta TCP numerica, da 1 a 65535.')
    fields['endpoint_path'] = {
        'label': 'Percorso endpoint', 'type': 'string', 'required': False,
        'help_text': 'Percorso opzionale, ad esempio /UA/Server; vuoto se non richiesto.'}
    defaults.setdefault('endpoint_path', '')
    # JSONB non conserva l'ordine: definire un ordinamento stabile anche al riavvio.
    canonical = ['host', 'port', 'endpoint_path', 'auth_mode', 'username', 'password',
                 'timeout', 'security_mode', 'security_policy', 'client_certificate',
                 'client_private_key', 'server_certificate', 'application_uri',
                 'user_certificate', 'user_private_key', 'namespace_uri']
    order = [key for key in canonical if key in fields] + sorted(set(fields) - set(canonical))
    fields = {key: fields[key] for key in order}
    for index, (key, spec) in enumerate(fields.items(), 1):
        spec.update(storage=f'connection_options.{key}', display_order=index)
    return fields, {key: defaults[key] for key in fields}


def migrate_options(machine, defaults):
    """Trasferisce le colonne nel JSON senza perdere opzioni o percorsi endpoint.
    Conflitti e URL non rappresentabili interrompono la migrazione. Riferimenti
    credenziali ed eventuali password_env già presenti rimangono nel JSON.
    Non inventa password mancanti e non applica obbligatorietà a configurazioni
    preesistenti incomplete, che restano da completare prima della lettura.
    """
    options = deepcopy(machine['connection_options'])
    if not isinstance(options, dict):
        raise ValueError('connection_options non è un oggetto')
    def merge(key, value):
        """Aggiunge un valore preservando i parametri espliciti; segnala conflitti."""
        if value is None:
            return
        if key in options and options[key] is not None and options[key] != value:
            raise ValueError(f'Parametri in conflitto per {key}')
        options[key] = value
    for key in ('host', 'port', 'username', 'credential_ref'):
        merge(key, machine.get(key))
    endpoint = machine.get('endpoint') or options.pop('endpoint', None)
    if machine.get('endpoint') and 'endpoint' in options:
        if options.pop('endpoint') != endpoint:
            raise ValueError('Endpoint in conflitto')
    if endpoint:
        parsed = urlsplit(endpoint)
        if (parsed.scheme != 'opc.tcp' or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError('Endpoint non rappresentabile con host/port/endpoint_path')
        merge('host', parsed.hostname)
        merge('port', parsed.port or 4840)
        merge('endpoint_path', parsed.path)
    if options.get('security_string'):
        pieces = options.pop('security_string').split(',')
        if len(pieces) not in (4, 5):
            raise ValueError('security_string non valida')
        for key, value in zip(('security_policy', 'security_mode', 'client_certificate',
                               'client_private_key', 'server_certificate'), pieces):
            merge(key, value)
    if 'auth_mode' not in options:
        options['auth_mode'] = ('certificate' if options.get('user_certificate') else
                                'username_password' if options.get('username') else 'anonymous')
    return {**deepcopy(defaults), **options}


def migrate(connection):
    """Esegue DDL e trasferimento sotto lock, verificando tutti i dati prima dei DROP.
    Richiede scanner fermo. Un errore annulla anche DDL e aggiornamento catalogo;
    nessuna riga dello storico o dell'anagrafica portale viene modificata.
    """
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
    with connection.cursor(row_factory=dict_row) as cur:
        cur.execute('SET LOCAL lock_timeout = \'5s\'')
        cur.execute('SELECT pg_try_advisory_xact_lock(726310904516) AS acquired')
        if not cur.fetchone()['acquired']:
            raise ValueError('Arrestare lo scanner prima della migrazione')
        cur.execute('LOCK TABLE public."SCN_protocols", public."SCN_work_unit" IN ACCESS EXCLUSIVE MODE')
        cur.execute('SELECT * FROM public."SCN_protocols"')
        protocols = cur.fetchall()
        lookup = {row['code']: row for row in protocols}
        if 'OPC_UA' not in lookup:
            raise ValueError('Caricare prima il profilo OPC_UA')
        opc = lookup['OPC_UA']
        fields, defaults = upgrade_opc_catalog(opc['fields'], opc['defaults'])
        cur.execute('UPDATE public."SCN_protocols" SET fields=%s, defaults=%s WHERE id=%s',
                    (Jsonb(fields), Jsonb(defaults), opc['id']))
        opc.update(fields=fields, defaults=defaults)
        cur.execute('SELECT * FROM public."SCN_work_unit" ORDER BY id')
        machines = cur.fetchall()
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='SCN_work_unit'")
        columns = {row['column_name'] for row in cur.fetchall()}
        if not columns.intersection(LEGACY):
            if 'protocol_id' not in columns:
                raise ValueError('Schema macchina non riconosciuto')
            return len(machines), False
        if not set(LEGACY).issubset(columns) or 'protocol_id' in columns:
            raise ValueError('Migrazione parziale: verificare lo schema')
        cur.execute('ALTER TABLE public."SCN_work_unit" ADD COLUMN protocol_id integer '
                    'REFERENCES public."SCN_protocols"(id) ON DELETE RESTRICT')
        expected = {}
        for row in machines:
            code = row['protocol']
            if code and code not in lookup:
                raise ValueError('Protocollo macchina non presente nel catalogo')
            protocol = lookup.get(code)
            params = migrate_options(row, protocol['defaults'] if protocol else {})
            pid = protocol['id'] if protocol else None
            cur.execute('UPDATE public."SCN_work_unit" SET protocol_id=%s, connection_options=%s WHERE id=%s',
                        (pid, Jsonb(params), row['id']))
            expected[row['id']] = {**{key: value for key, value in row.items() if key not in LEGACY},
                                   'protocol_id': pid, 'connection_options': params}
        # Confronto completo delle righe: verifica anche campi anagrafici e timestamp.
        cur.execute('SELECT * FROM public."SCN_work_unit" ORDER BY id')
        actual = [{key: value for key, value in row.items() if key not in LEGACY} for row in cur.fetchall()]
        if actual != list(expected.values()):
            raise ValueError('Verifica di conservazione dei dati non riuscita')
        cur.execute('ALTER TABLE public."SCN_work_unit" '
                    'ADD CONSTRAINT scn_work_unit_options_object CHECK (jsonb_typeof(connection_options) = \'object\')')
        # Nomi costanti, nessun CASCADE: dipendenze esterne impediscono il DROP.
        from psycopg import sql
        for key in LEGACY:
            cur.execute(sql.SQL('ALTER TABLE public."SCN_work_unit" DROP COLUMN {}').format(sql.Identifier(key)))
        cur.execute('CREATE INDEX scn_work_unit_protocol_id_index ON public."SCN_work_unit" (protocol_id)')
        return len(machines), True


def main():
    """Avvia anteprima con rollback o migrazione persistente; non stampa credenziali."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Conferma la transazione della migrazione')
    args = parser.parse_args()
    try:
        with connect('scanner', 'migrate-machine-protocols') as connection:
            with connection.transaction(force_rollback=not args.apply):
                count, changed = migrate(connection)
        print(f'Macchine verificate: {count}; schema ' + ('migrato' if changed else 'già aggiornato')
              + ('; modifiche salvate.' if args.apply else '; anteprima annullata con rollback.'))
        return 0
    except Exception as exc:
        # Niente valori del database o eccezioni SQL complete negli output.
        print(f'Migrazione annullata ({type(exc).__name__}). Nessuna modifica salvata.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
