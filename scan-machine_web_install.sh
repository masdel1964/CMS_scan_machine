#!/usr/bin/env bash
# Nome programma: scan-machine_web_install.sh
# Data creazione: 2026-11-25
# Data ultima modifica: 2026-11-25
# Creatore: MaxDel & AI
# Note: Installa Apache e pubblica i file del monitor scan-machine su Debian/Ubuntu.
set -euo pipefail

ARCHIVE="${1:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/scan-machine_web.tgz}"
DEST=/var/www/html
if (( EUID != 0 )); then
    echo "Eseguire con sudo: sudo bash $0 [percorso_archivio]" >&2
    exit 1
fi
if [[ ! -f "$ARCHIVE" ]] || ! command -v apt-get >/dev/null || ! command -v systemctl >/dev/null; then
    echo "Sono richiesti l'archivio web, Debian/Ubuntu, apt e systemd." >&2
    exit 1
fi
if ! id master >/dev/null 2>&1; then
    echo "Utente master mancante: installare prima scan-machine." >&2
    exit 1
fi
# Estrae esclusivamente i file previsti, prima di modificare il sistema.
STAGING=$(mktemp -d)
trap 'rm -rf -- "$STAGING"' EXIT
python3 - "$ARCHIVE" "$STAGING" <<'PY'
import pathlib, shutil, sys, tarfile
names = {'stato_macchine.html', 'stato_macchine.css', 'logo_cms.png',
         'logo_default.png', 'stato_macchine_config.json', 'readme.md'}
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    members = archive.getmembers()
    if len(members) != len(names) or {m.name for m in members} != names:
        sys.exit('Archivio web non valido: elenco file inatteso.')
    for member in members:
        if not member.isfile():
            sys.exit('Archivio web non valido: tipo file inatteso.')
        with archive.extractfile(member) as source, (pathlib.Path(sys.argv[2]) / member.name).open('wb') as target:
            shutil.copyfileobj(source, target)
PY
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y apache2 acl
if [[ -L "$DEST" || ( -e "$DEST" && ! -d "$DEST" ) ]]; then
    echo "Directory web non valida: $DEST" >&2
    exit 1
fi
mkdir -p "$DEST"
# La sostituzione atomica del JSON richiede scrittura sulla directory, senza
# cambiare proprietario o permessi degli altri contenuti del sito.
setfacl -m u:master:rwx "$DEST"
for file in stato_macchine.html stato_macchine.css logo_cms.png logo_default.png readme.md stato_macchine_config.json; do
    if [[ -L "$DEST/$file" || ( -e "$DEST/$file" && ! -f "$DEST/$file" ) ]]; then
        echo "File di destinazione non valido: $DEST/$file" >&2
        exit 1
    fi
    if [[ "$file" == stato_macchine_config.json && -e "$DEST/$file" ]]; then
        echo "Configurazione esistente conservata: $DEST/$file"
    elif [[ ! -f "$DEST/$file" ]] || ! cmp -s "$STAGING/$file" "$DEST/$file"; then
        install -m 0644 "$STAGING/$file" "$DEST/$file"
        echo "Installato: $DEST/$file"
    fi
done
# Il sito predefinito risponde sulla porta 80 quando nessun altro VirtualHost
# corrisponde al nome richiesto. I siti esistenti con ServerName restano attivi.
SITE=/etc/apache2/sites-available/000-000-scan-machine.conf
ENABLED=/etc/apache2/sites-enabled/000-000-scan-machine.conf
if [[ -e "$SITE" || -L "$SITE" ]]; then
    cp -a -- "$SITE" "$STAGING/previous-site"
    HAD_SITE=1
else
    HAD_SITE=0
fi
if [[ -L "$ENABLED" ]]; then HAD_ENABLED=1; else HAD_ENABLED=0; fi
cat > "$STAGING/site.conf" <<'APACHE'
<VirtualHost *:80>
    DocumentRoot /var/www/html
    <Directory /var/www/html>
        Options -Indexes +FollowSymLinks
        AllowOverride None
        Require all granted
        DirectoryIndex stato_macchine.html
    </Directory>
    ErrorLog ${APACHE_LOG_DIR}/scan-machine-error.log
    CustomLog ${APACHE_LOG_DIR}/scan-machine-access.log combined
</VirtualHost>
APACHE
install -m 0644 "$STAGING/site.conf" "$SITE"
a2ensite 000-000-scan-machine.conf >/dev/null
if ! apache2ctl configtest; then
    if (( HAD_SITE )); then cp -a -- "$STAGING/previous-site" "$SITE"; else rm -f -- "$SITE"; fi
    if (( ! HAD_ENABLED )); then a2dissite 000-000-scan-machine.conf >/dev/null; fi
    echo "Configurazione Apache non valida: modifica al sito ripristinata." >&2
    exit 1
fi
systemctl enable apache2
if systemctl is-active --quiet apache2; then
    systemctl reload apache2
else
    systemctl start apache2
fi
cat <<'MSG'
Installazione web completata. Aprire http://INDIRIZZO_SERVER/ oppure
http://INDIRIZZO_SERVER/stato_macchine.html.
Il JSON degli stati viene generato dal servizio scan-machine-json; avviare
scan-machine con /home/master/scan-machine/start dopo averlo configurato.
I VirtualHost già configurati per nomi specifici continuano ad avere priorità.
MSG
