#!/usr/bin/env bash
# Nome programma: scan-machine_install.sh
# Data creazione: 2026-11-19
# Data ultima modifica: 2026-11-27
# Creatore: MaxDel & AI
# Note: Installa o aggiorna scan-machine, dipendenze e monitor web da archivi tgz.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ARCHIVE="${1:-$SCRIPT_DIR/scan-machine_install_corrente.tgz}"
WEB_ARCHIVE="${2:-$SCRIPT_DIR/scan-machine_web.tgz}"
WEB_INSTALLER="$SCRIPT_DIR/scan-machine_web_install.sh"
DEST=/home/master/scan-machine
if (( EUID != 0 )); then
    echo "Eseguire con sudo: sudo bash $0 [archivio_scan] [archivio_web]" >&2
    exit 1
fi
if [[ ! -f "$ARCHIVE" ]]; then echo "Archivio non trovato: $ARCHIVE" >&2; exit 1; fi
if [[ ! -f "$WEB_ARCHIVE" || ! -f "$WEB_INSTALLER" ]]; then
    echo "Archivio web o installer web non trovato: $WEB_ARCHIVE, $WEB_INSTALLER" >&2; exit 1
fi
if ! command -v apt-get >/dev/null || ! command -v systemctl >/dev/null; then
    echo "Sono richiesti Debian/Ubuntu con apt e systemd." >&2; exit 1
fi
# Verifica la forma dell'archivio prima di estrarlo: nessun percorso assoluto o traversal.
python3 - "$ARCHIVE" <<'PY'
import sys, tarfile
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    for member in archive:
        parts = member.name.split('/')
        if member.name.startswith('/') or '..' in parts or parts[0] != 'scan-machine':
            sys.exit('Percorso non valido nell’archivio: ' + member.name)
        if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
            sys.exit('Tipo non ammesso nell’archivio: ' + member.name)
        if member.issym() or member.islnk():
            # L'ambiente virtuale sarà ricreato; rifiutare link pericolosi altrove.
            if not member.name.startswith('scan-machine/.venv/'):
                sys.exit('Link non ammesso nell’archivio: ' + member.name)
PY
# Le dipendenze servono anche durante gli aggiornamenti, ad esempio dopo un
# cambio di versione dei requisiti Python o su un sistema ripristinato.
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3 python3-venv python3-pip ca-certificates postgresql postgresql-contrib
# Un aggiornamento conserva configurazione locale, dati, dipendenze e file assenti
# dall'archivio. I file applicativi diversi vengono sostituiti atomicamente.
if [[ -e "$DEST" ]]; then
    if [[ ! -d "$DEST" || -L "$DEST" || ! -f "$DEST/scan_machines_start.py" ]]; then
        echo "Destinazione non riconosciuta come installazione scan-machine: $DEST" >&2
        exit 1
    fi
    python3 - "$ARCHIVE" "$DEST" <<'PYUPDATE'
import filecmp, os, pathlib, shutil, sys, tarfile, tempfile

archive_path, dest_arg = sys.argv[1:]
dest = pathlib.Path(dest_arg)
protected = {'.env', '.git', '.venv', 'logs', '__pycache__', 'parameters.conf'}
updated = 0
with tarfile.open(archive_path, 'r:gz') as archive:
    for member in archive:
        parts = pathlib.PurePosixPath(member.name).parts
        if len(parts) < 2 or any(part in protected for part in parts[1:]):
            continue
        if member.isdir():
            continue
        if not member.isfile():
            sys.exit('Tipo non ammesso per aggiornamento: ' + member.name)
        target = dest.joinpath(*parts[1:])
        # Evita di seguire link locali verso file esterni all'installazione.
        parent = dest
        for component in parts[1:-1]:
            parent = parent / component
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                sys.exit('Directory di destinazione non valida: ' + str(parent))
            if not parent.exists():
                parent.mkdir()
                os.chown(parent, dest.stat().st_uid, dest.stat().st_gid)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            sys.exit('File di destinazione non valido: ' + str(target))
        fd, temp_name = tempfile.mkstemp(prefix='.scan-update-', dir=parent)
        try:
            with os.fdopen(fd, 'wb') as out, archive.extractfile(member) as source:
                shutil.copyfileobj(source, out)
            if target.exists() and filecmp.cmp(temp_name, target, shallow=False):
                continue
            os.chmod(temp_name, member.mode & 0o777)
            os.chown(temp_name, dest.stat().st_uid, dest.stat().st_gid)
            os.replace(temp_name, target)
            updated += 1
            print('Aggiornato:', target.relative_to(dest))
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
print(f'Aggiornamento completato: {updated} file nuovi o modificati.')
PYUPDATE
    echo "Configurazione, database, ambiente virtuale e log conservati."
    if [[ ! -x "$DEST/.venv/bin/python" ]]; then
        runuser -u master -- python3 -m venv "$DEST/.venv"
    fi
    runuser -u master -- "$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements.txt"
    bash "$WEB_INSTALLER" "$WEB_ARCHIVE"
    echo "Rieseguire ./start per installare eventuali unità systemd modificate e riavviare i servizi."
    exit 0
fi
if ! id master >/dev/null 2>&1; then
    useradd --create-home --home-dir /home/master --user-group --shell /bin/bash master
fi
if [[ "$(id -gn master)" != master ]]; then
    echo "Il servizio richiede che il gruppo primario di master si chiami master." >&2; exit 1
fi
install -d -m 0750 -o master -g master /home/master
# Non ripristinare l'ambiente virtuale, che contiene percorsi e binari del sistema sorgente.
tar -xzf "$ARCHIVE" -C /home/master --no-same-owner --exclude='scan-machine/.venv' --exclude='scan-machine/.venv/*'
# Non importare credenziali o configurazioni private dal sistema sorgente.
install -m 0600 "$DEST/.env.example" "$DEST/.env"
rm -f "$DEST/logs/scan_machines.pid" "$DEST/logs/start.lock"
python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements.txt"
mkdir -p "$DEST/logs"
chown -R master:"$(id -gn master)" "$DEST"
[[ ! -f "$DEST/.env" ]] || chmod 600 "$DEST/.env"
"$DEST/.venv/bin/python" -c 'import psycopg, dotenv, opcua, cryptography'
# Un server locale è necessario per creare il database scanner.
systemctl enable --now postgresql
# Non riutilizzare né modificare database o ruoli preesistenti con lo stesso nome.
if [[ "$(runuser -u postgres -- psql -XAt -d postgres -c "SELECT count(*) FROM pg_database WHERE datname = 'scanner'")" != 0 ]] ||
   [[ "$(runuser -u postgres -- psql -XAt -d postgres -c "SELECT count(*) FROM pg_roles WHERE rolname = 'scanner'")" != 0 ]]; then
    echo "Database o ruolo PostgreSQL scanner già esistente: inizializzazione interrotta." >&2
    exit 1
fi
# La password non compare negli argomenti dei processi o nei log dello script.
"$DEST/.venv/bin/python" - "$DEST/.env" <<'PYCODE'
import os, secrets, subprocess, sys
from dotenv import set_key
path = sys.argv[1]
if not os.path.exists(path):
    with open(path, 'w', encoding='utf-8'):
        pass
os.chmod(path, 0o600)
password = secrets.token_urlsafe(32)
# La password generata usa caratteri URL-safe e il testo SQL passa su stdin.
sql = "CREATE ROLE scanner LOGIN PASSWORD '" + password + "';\nCREATE DATABASE scanner OWNER scanner;\n"
subprocess.run(['runuser', '-u', 'postgres', '--', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-d', 'postgres'], input=sql, text=True, check=True)
for key, value in {'SCANNER_DB_HOST': '127.0.0.1', 'SCANNER_DB_PORT': '5432',
                   'SCANNER_DB_NAME': 'scanner', 'SCANNER_DB_USER': 'scanner',
                   'SCANNER_DB_PASSWORD': password, 'SCANNER_DB_CONNECT_TIMEOUT': '5',
                   'SCANNER_DB_SSLMODE': 'prefer'}.items():
    set_key(path, key, value)
PYCODE
chown master:master "$DEST/.env"
# Ambiente pulito: credenziali esterne non devono prevalere sul nuovo .env.
runuser -u master -- env -i HOME=/home/master PATH=/usr/bin:/bin \
    "$DEST/.venv/bin/python" "$DEST/scripts/create_scanner_database.py"
bash "$WEB_INSTALLER" "$WEB_ARCHIVE"
cat <<'MSG'
Installazione completata: PostgreSQL locale e database scanner creati.
Le sei tabelle sono inizializzate con sette stati e il protocollo OPC-UA.
La password del ruolo scanner è nel file /home/master/scan-machine/.env.
Verificare nel file .env i parametri del database portale; il portale e le sue
anagrafiche non vengono creati. Configurare le macchine prima di avviare:
  cd /home/master/scan-machine
  .venv/bin/python scan_machines_start.py --check-db
  ./start
Il comando ./start installa e avvia i servizi scanner e JSON.
Il monitor web è disponibile in /var/www/html tramite Apache.
MSG
