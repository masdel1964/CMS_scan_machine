#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Nome programma: scan_machines_stop.py
# Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
# Data ultima modifica: 2026-11-10
# Creatore: MaxDel & AI
# Note: Arresto controllato dello scanner mediante verifica del PID e invio di SIGTERM.
# -----------------------------------------------------------------------------
"""Arresta il processo scan_machines_start.py registrato nel file PID."""
import os
from pathlib import Path
import signal
import sys
import time

STOP_TIMEOUT_SECONDS = 10
ROOT = Path(__file__).resolve().parent
PID_FILE = ROOT / 'logs' / 'scan_machines.pid'
START_SCRIPT = ROOT / 'scan_machines_start.py'


def process_identity(pid):
    """Verifica tramite /proc che il PID appartenga allo scanner di questa directory.
    Restituisce starttime per rilevare il riutilizzo del PID, oppure None se il processo
    è assente, zombie o estraneo. Non invia segnali durante la verifica."""
    try:
        proc = Path(f'/proc/{pid}')
        # Il nome processo può contenere spazi o parentesi: separa dopo l’ultima ')'.
        stat = (proc / 'stat').read_text().rsplit(')', 1)[1].split()
        if stat[0] == 'Z':
            return None
        args = (proc / 'cmdline').read_bytes().split(b'\0')
        cwd = proc.joinpath('cwd').resolve()
        for argument in args[1:]:
            if not argument:
                continue
            candidate = Path(os.fsdecode(argument))
            if candidate.name != START_SCRIPT.name:
                continue
            if not candidate.is_absolute():
                candidate = cwd / candidate
            if candidate.resolve() == START_SCRIPT:
                return stat[19]  # /proc stat: starttime, campo 22
    except (FileNotFoundError, ProcessLookupError):
        pass
    return None


def clear_pid_file(pid):
    """Rimuove il PID registrato soltanto se coincide ancora con quello esaminato.
    Evita di cancellare la registrazione di un nuovo processo avviato nel frattempo."""
    if PID_FILE.exists() and PID_FILE.read_text().strip() == str(pid):
        PID_FILE.unlink()


def main():
    """Legge e valida il PID, verifica l’identità e invia SIGTERM allo scanner.
    Attende fino a STOP_TIMEOUT_SECONDS senza forzare l’arresto; pulisce i PID obsoleti.
    Restituisce 0 per processo fermo e 1 per timeout o problemi di accesso."""
    try:
        if not PID_FILE.exists():
            print('Nessuna scansione registrata in esecuzione.')
            return 0
        try:
            pid = int(PID_FILE.read_text().strip())
        except ValueError:
            print('File PID non valido: nessun processo arrestato.', file=sys.stderr)
            return 1
        if pid <= 1:
            print('PID non valido: nessun processo arrestato.', file=sys.stderr)
            return 1
        identity = process_identity(pid)
        if identity is None:
            clear_pid_file(pid)
            print('Scansione non attiva; rimossa la registrazione obsoleta.')
            return 0
        # SIGTERM funziona anche con nohup; lo scanner gestisce l’uscita ordinata.
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            clear_pid_file(pid)
            print('Scansione già terminata.')
            return 0
        # Il timeout misura tempo monotono, indipendente da correzioni dell’orologio.
        deadline = time.monotonic() + STOP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if process_identity(pid) != identity:
                clear_pid_file(pid)
                print(f'Scansione arrestata (PID {pid}).')
                return 0
            time.sleep(0.1)
        print('Arresto richiesto, ma il processo è ancora attivo. '
              'Verificare il log e i timeout del driver.', file=sys.stderr)
        return 1
    except (OSError, PermissionError) as exc:
        print(f'Impossibile completare l’arresto ({type(exc).__name__}).', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
