#!/usr/bin/env python3
"""Esporta gli intervalli macchina aperti in un JSON per il monitor pubblico.

Eseguire periodicamente con l'ambiente Python del progetto. Il database viene
letto in sola lettura e il file è sostituito solo dopo una scrittura completa.
"""
import argparse
import configparser
import math
import time
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

if __package__:
    from .sync_database import connect
else:
    from sync_database import connect

OUTPUT = Path('/var/www/html/stato_macchine.json')
PARAMETERS = Path(__file__).resolve().parent.parent / 'parameters.conf'
QUERY = '''
SELECT m.name, site.name, area.name, state.code, state.name, state.color,
       history.last_observed_at
FROM public."SCN_work_unit_state" AS history
JOIN public."SCN_work_unit" AS m ON m.id = history.work_unit_id
JOIN public."SCN_state" AS state ON state.id = history.state_id
LEFT JOIN public."SCN_area" AS area ON area.id = history.area_id
LEFT JOIN public."SCN_sites" AS site ON site.id = area.site_id
WHERE history.ended_at IS NULL
ORDER BY site.name, area.name, m.name, m.id
'''


def export(output):
    with connect('scanner', 'scan-machine-public-status') as conn:
        with conn.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
            cursor.execute(QUERY)
            records = cursor.fetchall()
    machines = [dict(name=name, plant=plant, department=department,
                     state=code, state_name=state_name, color=color,
                     last_observed_at=observed.isoformat() if observed else None)
                for name, plant, department, code, state_name, color, observed in records]
    payload = {'generated_at': datetime.now(timezone.utc).isoformat(), 'machines': machines}
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=output.parent,
                                         prefix='.stato-macchine-', delete=False) as temp:
            temp_name = temp.name
            json.dump(payload, temp, ensure_ascii=False, indent=2)
            temp.write('\n')
            temp.flush()
            os.fchmod(temp.fileno(), 0o644)
            os.fsync(temp.fileno())
        os.replace(temp_name, output)
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)
    return len(machines)


def read_interval():
    """Legge l'intervallo del servizio JSON, espresso in secondi."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string('[scanner]\n' + PARAMETERS.read_text(encoding='utf-8'))
        value = parser.getfloat('scanner', 'JSON_INTERVAL_SECONDS')
    except (OSError, UnicodeError, configparser.Error, ValueError) as exc:
        raise ValueError('JSON_INTERVAL_SECONDS non valido in parameters.conf') from exc
    if not math.isfinite(value) or value < 1:
        raise ValueError('JSON_INTERVAL_SECONDS deve essere almeno 1 secondo')
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT, help='Percorso del JSON di destinazione')
    parser.add_argument('--loop', action='store_true', help='Aggiorna periodicamente il JSON')
    args = parser.parse_args()
    try:
        interval = read_interval() if args.loop else None
        while True:
            started = time.monotonic()
            try:
                count = export(args.output)
                print(f'Aggiornato {args.output}: {count} stati aperti.', flush=True)
            except Exception as exc:
                if not args.loop:
                    raise
                state = getattr(exc, 'sqlstate', None)
                detail = f' SQLSTATE={state}.' if state else ''
                print(f'Esportazione non riuscita ({type(exc).__name__}).{detail}', file=sys.stderr, flush=True)
            if not args.loop:
                break
            time.sleep(max(0, interval - (time.monotonic() - started)))
    except Exception as exc:
        state = getattr(exc, 'sqlstate', None)
        detail = f' SQLSTATE={state}.' if state else ''
        print(f'Esportazione non riuscita ({type(exc).__name__}).{detail} '
              'Verificare database, dipendenze e permessi del file.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
