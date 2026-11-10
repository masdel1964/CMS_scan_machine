# Gestione dei parametri macchina

`configure_machines.py` gestisce i parametri di collegamento delle macchine già
presenti in `scanner.public."SCN_work_unit"`. L'anagrafica è alimentata da
`scripts/sincro_machines.py`.

Tutti i programmi che accedono ai database leggono automaticamente il file
`/home/master/scan-machine/.env` tramite `scripts/sync_database.py`, a prescindere
dalla directory corrente. I parametri sono `PORTALE_DB_*` e `SCANNER_DB_*`
(host, porta, nome database, utente, password, timeout e sslmode opzionale).
Le variabili già presenti nell'ambiente del processo hanno precedenza sul file.
Non sono presenti credenziali nei sorgenti Python. `.env.example` contiene il
modello e `requirements.txt` le dipendenze. Non serve eseguire `source .env`.

Usare l'ambiente Python del progetto:

```sh
cd /home/master/scan-machine
.venv/bin/python configure_machines.py --check-db
.venv/bin/python configure_machines.py list
.venv/bin/python configure_machines.py show 1
.venv/bin/python configure_machines.py set 1 --protocol OPC_UA --host 192.168.1.10 --port 4840
.venv/bin/python configure_machines.py set 1 --endpoint opc.tcp://192.168.1.10:4840 --username operatore
.venv/bin/python configure_machines.py set 1 --credential-ref macchine/macchina-1
.venv/bin/python configure_machines.py set 1 --connection-options '{"timeout": 5}'
.venv/bin/python configure_machines.py set 1 --clear username credential_ref
```

Senza comando, il programma mostra l'elenco delle macchine. `show` include anche
utente, riferimento credenziale e opzioni JSON. `set` aggiunge o modifica soltanto
i parametri indicati e non riscrive righe invariate. Il protocollo è una stringa
libera, così da poter supportare driver diversi.

`--connection-options` richiede un oggetto JSON e sostituisce l'intero oggetto
precedente. `--clear` accetta i nomi dei campi con underscore (`credential_ref`,
`connection_options`); imposta NULL, oppure `{}` per le opzioni JSON.
La porta deve essere un intero tra 1 e 65535. Le password macchina possono essere
gestite esternamente tramite `credential_ref`.

Le scritture sono transazionali. Il programma non modifica ID, codice, nome,
`is_connected` o `synced_at` (data della sincronizzazione dell'anagrafica).
Non crea nuove macchine e non avvia comunicazioni con le macchine.

## Driver e stato istantaneo

`SCN_work_unit.driver_name` contiene il nome del file driver nella cartella
`drivers`, ad esempio `tornio.py`. Il campo è facoltativo finché il driver
non è disponibile. La sincronizzazione dell'anagrafica conserva il valore.

```sh
.venv/bin/python configure_machines.py drivers
.venv/bin/python configure_machines.py set 1 --driver-name tornio.py
.venv/bin/python configure_machines.py set 1 --clear driver_name
```

L'assegnazione verifica che il file esista nella cartella drivers, senza
eseguirlo. Il driver implementa `read_state(machine, states)` e restituisce
l'ID intero di uno stato presente in `SCN_state`. Se non viene trovato uno stato
alternativo, il valore predefinito è lo stato con codice `UNKNOWN` (stato sconosciuto):
il driver può restituire `None` e il runtime risolve automaticamente l'ID di UNKNOWN. Il modulo `driver_runtime.py`
fornisce il caricamento e la validazione del risultato per la scansione.
Il contratto completo è descritto in [drivers/README.md](drivers/README.md).

## Storico stati e trasferimento

`scanner.public."SCN_work_unit_state"` replica la struttura verificata di
`portale.public."PRD_work_unit_state"`: colonne, sequenza ID, colonne generate
anno/mese/settimana in Europe/Rome, controlli, indici e vincolo di non
sovrapposizione degli intervalli (estensione btree_gist).
Le chiavi esterne di macchina e stato puntano a SCN_work_unit e SCN_state.
`area_id` conserva l'ID reparto del portale senza chiave esterna, poiché
scanner non contiene una tabella reparti e PostgreSQL non supporta FK tra database.

Il campo aggiuntivo `is_transferred boolean NOT NULL DEFAULT false` indica:

- `false`: record da trasferire al portale;
- `true`: trasferimento confermato.

È presente un indice parziale sui record da trasferire. Il futuro processo di
trasferimento dovrà impostare true solo dopo la conferma della scrittura nel
portale; chi modifica un record già trasferito dovrà riportarlo a false.
Non è ancora implementato alcun processo di trasferimento automatico.
Lo script SQL di prima creazione è `scripts/create_work_unit_state.sql`;
non deve essere rieseguito sulla tabella esistente. La creazione non copia dati.


## Acquisizione ciclica degli stati

`scan_machines_start.py` legge le macchine di SCN_work_unit con `is_connected = true`
e `driver_name` valorizzato. Il parametro in testa `READ_INTERVAL_SECONDS`
definisce il periodo in secondi (default 5, minimo 1 per la precisione dello
storico). La connessione usa il `.env` condiviso, con precedenza delle variabili
d’ambiente SCANNER_DB_*.

```sh
cd /home/master/scan-machine
.venv/bin/python scan_machines_start.py --check-db
.venv/bin/python scan_machines_start.py --once
.venv/bin/python scan_machines_start.py
```

Il comando senza opzioni continua fino a Ctrl+C. Un lock PostgreSQL impedisce
due istanze contemporanee. I cicli sono sequenziali: se una lettura supera il
periodo non si avvia una scansione sovrapposta. I driver devono gestire i propri
timeout. Una perdita di connessione al database interrompe il programma;
non è configurato un riavvio automatico.

La prima lettura apre un intervallo in SCN_work_unit_state. A stato invariato
si aggiorna last_observed_at; un cambio di stato, reparto o qualità chiude
l'intervallo corrente e ne apre uno nuovo nello stesso istante. I tempi sono
UTC, con precisione al secondo come nella tabella; letture con timestamp uguale
o precedente all'ultima osservazione vengono saltate. I campi anno/mese/settimana
sono calcolati dal database nel fuso Europe/Rome. Ogni intervallo ha un UUID
source_event_id stabile, source DRIVER, qualità MISSING per UNKNOWN e DIRECT
per gli altri stati. Ogni inserimento o aggiornamento imposta is_transferred=false.

Il reparto è quello sincronizzato in SCN_work_unit.area_id: eseguire
scripts/sincro_machines.py per aggiornarlo dal portale. Errori di driver o
salvataggio vengono segnalati per macchina e non bloccano le altre; una lettura
fallita non crea un'osservazione. Il driver senza stato alternativo usa UNKNOWN.
Macchine disabilitate o senza driver non vengono lette: il programma non ne
chiude automaticamente gli intervalli già aperti. La base BLM_LS5 restituisce
attualmente sempre UNKNOWN, senza comunicare con l'hardware.

Non vengono avviati servizi, modificati il servizio di acquisizione esistente
o trasferiti record al portale.

## Arresto della scansione

Per fermare il programma avviato con scan_machines_start.py:

```sh
cd /home/master/scan-machine
.venv/bin/python scan_machines_stop.py
```

Il programma di avvio registra il proprio PID in `logs/scan_machines.pid`
dopo aver acquisito il lock e rimuove il file all'uscita. Lo stop verifica che
il PID corrisponda allo script di avvio in questa directory, invia SIGTERM e
attende fino a `STOP_TIMEOUT_SECONDS` (default 10 secondi). Non forza l'arresto
se il processo non risponde; segnala il problema e lascia il PID disponibile.
Eseguirlo con lo stesso utente del programma di avvio.

## Pulizia dello storico

`scan_machines_clean.py` svuota esclusivamente `scanner.SCN_work_unit_state`
usando la connessione scanner del `.env` condiviso. Conserva struttura,
indici e sequenza degli ID. Non usa CASCADE e non modifica altre tabelle.
Richiede che lo scanner sia fermo e usa lo stesso lock per impedirne l'avvio
durante la pulizia. Il comando elimina tutti i dati dello storico:

```sh
cd /home/master/scan-machine
.venv/bin/python scan_machines_clean.py
```


## Convenzioni di documentazione

Le regole permanenti sono in [AGENTS.md](AGENTS.md). Ogni programma include
nome, data di creazione, ultima modifica, creatore MaxDel & AI e note descrittive.
Le date storiche ricostruite dalla cronologia sono esplicitamente indicate.
Le nuove modifiche devono mantenere aggiornati intestazione, commenti e istruzioni.
