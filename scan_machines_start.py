#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: scan_machines_start.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Acquisizione ciclica degli stati macchina e manutenzione degli intervalli dello storico.
# -----------------------------------------------------------------------------
"""Acquisisce periodicamente gli stati macchina e mantiene lo storico scanner."""
import argparse
import configparser
from datetime import datetime, timezone
import logging
import math
import os
import signal
from pathlib import Path
import time
from uuid import uuid4

from scripts.sync_database import connect as database_connect
from driver_runtime import read_machine_state
from protocol_config import ProtocolConfigurationError

# Configurazione risolta rispetto al progetto, indipendente dalla directory di avvio.
PARAMETERS_FILE = Path(__file__).resolve().parent / 'parameters.conf'

# Connessione scanner: file .env del progetto, caricato dalla funzione condivisa.
# Le variabili d’ambiente SCANNER_DB_* hanno precedenza sul file.
HISTORY_TABLE = 'public."SCN_work_unit_state"'
# Lo stesso identificatore viene usato dalla pulizia per escludere operazioni concorrenti.
LOCK_ID = 726310904516
LOG = logging.getLogger('scan_machines')
PID_FILE = Path(__file__).resolve().parent / 'logs' / 'scan_machines.pid'


def read_interval_seconds(path=None):
    """Legge READ_INTERVAL_SECONDS dal file parameters.conf senza eseguire codice.

    Il file contiene coppie chiave=valore senza sezioni; il percorso predefinito
    è relativo al programma, non alla directory corrente. Restituisce un numero
    finito di secondi >=1. File assente, illeggibile o parametro non valido
    sollevano ValueError prima di aprire il database. Nessun fallback implicito.
    path permette verifiche con un file temporaneo senza modificare quello reale.
    """
    path = PARAMETERS_FILE if path is None else Path(path)
    parameters = configparser.ConfigParser(interpolation=None)
    try:
        # Sezione interna per leggere un semplice file chiave=valore con commenti.
        parameters.read_string('[scanner]\n' + path.read_text(encoding='utf-8'))
        if parameters.sections() != ['scanner']:
            raise ValueError('Sezioni non previste')
        interval = parameters.getfloat('scanner', 'READ_INTERVAL_SECONDS')
    except (OSError, UnicodeError, configparser.Error, ValueError) as exc:
        raise ValueError('parameters.conf: file non leggibile o READ_INTERVAL_SECONDS non valido') from exc
    if not math.isfinite(interval) or interval < 1:
        raise ValueError('parameters.conf: READ_INTERVAL_SECONDS deve essere finito e almeno 1 secondo')
    return interval


def record_state(connection, machine, state_id, observed_at, quality='DIRECT'):
    """Registra un’osservazione e restituisce inserted, updated oppure skipped.
    La riga aperta è bloccata: a stato invariato si estende last_observed_at;
    al cambio di stato, reparto o qualità si chiude l’intervallo e se ne apre un altro.
    Ogni scrittura azzera is_transferred. Il chiamante deve usare una transazione.
    Le letture non successive all’ultima osservazione non modificano lo storico."""
    if machine.get('area_id') is None:
        raise ValueError('Reparto mancante: eseguire scripts/sincro_machines.py')
    with connection.cursor() as cursor:
        cursor.execute(f'''SELECT id, state_id, area_id, started_at,
                                 last_observed_at, source, quality, is_simulated
                          FROM {HISTORY_TABLE}
                          WHERE work_unit_id = %s AND ended_at IS NULL FOR UPDATE''',
                       (machine['id'],))
        # FOR UPDATE protegge la chiusura e l’estensione dell’intervallo aperto.
        current = cursor.fetchone()
        if current:
            row_id, old_state, area_id, started_at, last_observed, source, old_quality, simulated = current
            if observed_at <= last_observed:
                return 'skipped'
            if (old_state, area_id, source, old_quality, simulated) == (
                    state_id, machine['area_id'], 'DRIVER', quality, False):
                cursor.execute(f'''UPDATE {HISTORY_TABLE}
                    SET last_observed_at = %s, updated_at = %s, is_transferred = false
                    WHERE id = %s''', (observed_at, observed_at, row_id))
                return 'updated'
            if observed_at <= started_at:
                return 'skipped'
            # Gli intervalli sono [inizio, fine): il nuovo inizia dove termina il vecchio.
            cursor.execute(f'''UPDATE {HISTORY_TABLE}
                SET ended_at = %s, updated_at = %s, is_transferred = false
                WHERE id = %s''', (observed_at, observed_at, row_id))
        # UUID stabile per identificare l’evento nei futuri trasferimenti al portale.
        cursor.execute(f'''INSERT INTO {HISTORY_TABLE}
            (work_unit_id, state_id, area_id, started_at, last_observed_at,
             source, quality, is_simulated, source_event_id, created_at, updated_at,
             is_transferred)
            VALUES (%s, %s, %s, %s, %s, 'DRIVER', %s, false, %s, %s, %s, false)''',
            (machine['id'], state_id, machine['area_id'], observed_at, observed_at,
             quality, uuid4(), observed_at, observed_at))
        return 'inserted'


def scan_once(connection):
    """Legge le macchine collegate con driver e processa ciascuna separatamente.
    Il runtime valida il protocollo e i parametri JSONB prima della lettura.
    Usa timestamp UTC al secondo, qualità MISSING per UNKNOWN e DIRECT negli altri casi.
    Ogni salvataggio ha una transazione propria: l’errore di una macchina non annulla
    le altre; una connessione interrotta viene invece propagata al ciclo principale.
    Restituisce i contatori di nuovi intervalli, aggiornamenti, letture saltate ed errori."""
    from psycopg.rows import dict_row

    with connection.transaction():
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute('''SELECT * FROM public."SCN_work_unit"
                WHERE is_connected IS TRUE AND NULLIF(btrim(driver_name), '') IS NOT NULL
                ORDER BY id''')
            machines = cursor.fetchall()
    counts = dict(inserted=0, updated=0, skipped=0, errors=0)
    for machine in machines:
        try:
            # Non tenere aperta una transazione durante la comunicazione macchina.
            state_id = read_machine_state(connection, machine)
            observed_at = datetime.now(timezone.utc).replace(microsecond=0)
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute('SELECT code FROM public."SCN_state" WHERE id = %s', (state_id,))
                    row = cursor.fetchone()
                    if row is None:
                        raise ValueError('Stato non più presente in SCN_state')
                quality = 'MISSING' if row[0] == 'UNKNOWN' else 'DIRECT'
                action = record_state(connection, machine, state_id, observed_at, quality)
            counts[action] += 1
        except Exception as exc:
            counts['errors'] += 1
            # Evitare dettagli dei driver che potrebbero contenere credenziali.
            if isinstance(exc, ProtocolConfigurationError):
                # Solo i nostri errori di validazione hanno messaggi sicuri:
                # nomi dei parametri, senza valori o credenziali.
                LOG.error('Macchina id=%s: configurazione non valida: %s', machine['id'], exc)
            else:
                LOG.error('Macchina id=%s: lettura/salvataggio non riusciti (%s)',
                          machine['id'], type(exc).__name__)
            if connection.closed or connection.broken:
                raise
    LOG.info('Ciclo: macchine=%s nuovi_intervalli=%s aggiornati=%s saltati=%s errori=%s',
             len(machines), counts['inserted'], counts['updated'], counts['skipped'], counts['errors'])
    return counts


def run(once=False):
    """Esegue un solo ciclo o continua al periodo letto da parameters.conf.
    Il lock di sessione impedisce acquisizioni concorrenti; il PID viene pubblicato
    solo dopo il lock e rimosso nel finally. I cicli non si sovrappongono.
    La connessione usa autocommit, con transazioni esplicite per i salvataggi."""
    interval_seconds = read_interval_seconds()
    LOG.info('Intervallo di scansione: %s secondi', interval_seconds)
    with database_connect('scanner', 'scan-machines-start') as connection:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_try_advisory_lock(%s)', (LOCK_ID,))
            if not cursor.fetchone()[0]:
                raise ValueError('Una scansione è già in esecuzione')
        try:
            # Pubblica il PID solo dopo aver ottenuto l’esclusiva sullo scanner.
            PID_FILE.parent.mkdir(parents=True, exist_ok=True)
            PID_FILE.write_text(str(os.getpid()) + '\n')
            while True:
                started = time.monotonic()
                counts = scan_once(connection)
                if once:
                    return 1 if counts['errors'] else 0
                # Cicli sequenziali: nessuna lettura sovrapposta se un ciclo è lento.
                time.sleep(max(0, interval_seconds - (time.monotonic() - started)))
        finally:
            if PID_FILE.exists() and PID_FILE.read_text().strip() == str(os.getpid()):
                PID_FILE.unlink()
            if not connection.closed and not connection.broken:
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_unlock(%s)', (LOCK_ID,))


def request_stop(signum, frame):
    """Converte SIGTERM e SIGINT in KeyboardInterrupt per attraversare i blocchi finally.
    Questo consente la pulizia del PID e il rilascio del lock anche con avvio nohup."""
    raise KeyboardInterrupt


def main(argv=None):
    """Configura CLI, segnali e log, poi esegue la verifica database o la scansione.
    Ctrl+C o lo stop terminano regolarmente; gli errori fatali restituiscono codice 1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Esegue un solo ciclo e termina')
    parser.add_argument('--check-db', action='store_true', help='Verifica solo la connessione')
    args = parser.parse_args(argv)
    if args.once and args.check_db:
        parser.error('Usare --once oppure --check-db')
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    try:
        if args.check_db:
            with database_connect('scanner', 'scan-machines-start') as connection:
                LOG.info('Connessione verificata a %s', connection.info.dbname)
            return 0
        return run(args.once)
    except KeyboardInterrupt:
        LOG.info('Scansione terminata.')
        return 0
    except ValueError as exc:
        LOG.error('%s', exc)
    except Exception as exc:
        LOG.error('Scansione interrotta (%s): verificare driver, connessione e schema', type(exc).__name__)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
