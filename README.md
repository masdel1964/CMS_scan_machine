<!--
Nome programma: README.md
Data creazione: non disponibile
Data ultima modifica: 2026-11-16
Creatore: MaxDel & AI
Note: Configurazione, protocolli e gestione dello scanner.
-->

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
.venv/bin/python configure_machines.py protocols
.venv/bin/python configure_machines.py protocols OPC_UA
.venv/bin/python configure_machines.py list
.venv/bin/python configure_machines.py show 3
.venv/bin/python configure_machines.py set 3 --protocol-id 1 --connection-options-file /percorso/parametri-blm.json
```

## Comandi del configuratore

| Comando / opzione | Funzione |
| --- | --- |
| `protocols` | Elenca ID, codice, nome e abilitazione dei protocolli |
| `protocols OPC_UA` oppure `protocols 1` | Mostra campi, condizioni e default del protocollo |
| `list` oppure nessun comando | Elenca le macchine con protocol_id e protocol_code |
| `show ID` | Mostra la configurazione macchina con segreti mascherati |
| `drivers` | Elenca i file driver disponibili |
| `set ID --protocol OPC_UA` | Seleziona il protocollo per codice; fornire anche i parametri richiesti |
| `set ID --protocol-id 1` | Seleziona il protocollo per ID, in alternativa al codice |
| `--connection-options` / `--connection-options-file` | Sostituiscono il JSON completo |
| `--merge-options` / `--merge-options-file` | Aggiornano solo le chiavi JSON indicate |
| `--clear driver_name` | Rimuove l'assegnazione del driver |
| `--clear protocol_id connection_options` | Rimuove il protocollo e svuota i parametri |

Le opzioni di modifica seguono sempre `set ID`. Usare `--check-db` da solo.
Il configuratore opera da riga di comando: non apre una maschera interattiva.
Gli errori restituiscono codice di uscita 1 e annullano l'intera modifica;
configurazioni salvate o già invariate restituiscono 0. Non esegue letture OPC-UA
né scrive osservazioni nello storico: `show` verifica i dati memorizzati, non
la raggiungibilità della macchina.

`SCN_work_unit.protocol_id` riferisce `SCN_protocols.id`. Tutti i parametri di
collegamento, inclusa l'eventuale password in chiaro, sono nell'unico JSONB
`connection_options`. Host e porta sono separati: la porta è un numero JSON.
Le vecchie colonne protocol, host, port, endpoint, username e credential_ref
sono state sostituite. Per dettagli, campi e default consultare [PROTOCOLS.md](PROTOCOLS.md).

`show` maschera password e altri campi riservati; non riutilizzare `***` come
password reale. `set` valida il protocollo attivo e i suoi parametri, applica i
default soltanto alle chiavi mancanti e non riscrive configurazioni invariate.
Le modifiche al solo driver non richiedono di completare i parametri macchina.

`--connection-options` accetta un oggetto JSON e sostituisce l'intero oggetto
precedente, così come `--connection-options-file`. Per credenziali reali usare
un file locale con accesso limitato ed evitare password nella cronologia shell.
Esempio di file (valore password fittizio):

```json
{
  "host": "10.6.0.24",
  "port": 48020,
  "auth_mode": "username_password",
  "username": "opcClient",
  "password": "SOSTITUIRE",
  "timeout": 2,
  "security_mode": "None",
  "security_policy": "None"
}
```

`--clear` accetta driver_name, protocol_id e connection_options. Per azzerare
una connessione usare insieme `--clear protocol_id connection_options`.
Se il protocollo rimane assegnato, le opzioni devono soddisfare le sue regole;
una configurazione incompleta viene rifiutata. Cambiando protocollo occorre
fornire i parametri del nuovo: quelli del precedente non sono riutilizzati
implicitamente. L'anagrafica, is_connected e synced_at non vengono modificati.

Per selezionare il protocollo tramite codice usare `--protocol OPC_UA` in
alternativa a `--protocol-id 1`. `protocols OPC_UA` (oppure `protocols 1`)
mostra definizioni dei campi, condizioni e default del catalogo.

Per cambiare soltanto alcuni parametri senza riscrivere il JSON completo:

```sh
.venv/bin/python configure_machines.py set 3 --merge-options '{"timeout": 5}'
.venv/bin/python configure_machines.py set 3 --merge-options-file /percorso/password-blm.json
```

Il secondo file può contenere solo `{"password": "SOSTITUIRE"}`. Gli altri
parametri vengono conservati, i default applicati e l'intera configurazione
validata prima del salvataggio. L'unione opera sulle chiavi di primo livello:
un oggetto annidato viene sostituito interamente; null azzera il valore della
chiave, purché la configurazione risultante resti valida. Non combinare patch e
sostituzione completa, né usare la patch per cambiare protocollo. Le password
rimangono mascherate in `show`.

Per aggiornare un database con il vecchio schema, arrestare prima lo scanner:

```sh
.venv/bin/python scripts/migrate_machine_protocols.py
.venv/bin/python scripts/migrate_machine_protocols.py --apply
```

Il primo comando verifica la migrazione con rollback; il secondo la rende
persistente. La migrazione è atomica e conserva parametri, percorsi endpoint e
dati anagrafici; non modifica lo storico. Catalogo e sincronizzatore delle
macchine sono aggiornati allo stesso modello. Le password mancanti restano da
compilare: la migrazione non le inventa e non apre connessioni alle macchine.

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

La preparazione dei parametri è unica per tutti i driver: protocol_id deve
riferire un protocollo attivo e connection_options viene completato con i
default e validato prima della lettura. Il codice protocollo viene passato al
driver come protocol_code. Un protocollo mancante genera errore anche per i
driver base; non viene registrato UNKNOWN come sostituto di una configurazione
incompleta. Il modello driver_esempio.py usa il timeout del JSONB.

Lo scanner riporta nel log i nomi dei parametri di configurazione mancanti,
senza stampare i valori. Per gli errori delle librerie registra solo il tipo.
Il riepilogo della revisione di tutti i programmi è in
[PROTOCOLS.md](PROTOCOLS.md#percorso-comune-di-lettura-e-revisione-dei-programmi).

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
e `driver_name` valorizzato. L'intervallo comune è letto all'avvio dal file
[parameters.conf](parameters.conf), nella directory del progetto:

```ini
READ_INTERVAL_SECONDS = 5
```

Il file contiene coppie chiave=valore senza sezioni. Il valore è espresso in
secondi, deve essere finito e almeno 1; sono ammessi decimali con punto. Se il
file manca o il parametro non è valido, la scansione non parte. Il percorso è
indipendente dalla directory di lancio. Riavviare lo scanner dopo una modifica;
il file non viene riletto a ogni ciclo. `--once` valida comunque il parametro,
mentre `--check-db` verifica soltanto il database e non legge parameters.conf.
Se un ciclo supera l'intervallo, quello successivo parte senza attesa aggiuntiva,
sempre senza sovrapposizioni.

La connessione usa il `.env` condiviso, con precedenza delle variabili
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
con avvio manuale non è configurato un riavvio automatico. Il servizio systemd
si riavvia invece dopo 10 secondi in caso di errore.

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
chiude automaticamente gli intervalli già aperti. BLM_LS5 comunica via OPC-UA
con i parametri JSONB e applica la mappatura degli stati macchina; gli altri
driver base restituiscono UNKNOWN finché la lettura hardware non è implementata.

Lo scanner non trasferisce record al portale.

## Script Linux

Eseguire gli script dalla cartella del progetto, ad esempio:

```sh
cd /home/master/scan-machine
./status
```

| Comando | Funzionamento sintetico |
| --- | --- |
| `./start` | Verifica e installa l'unità systemd, abilita l'avvio al boot e avvia la scansione. Arresta un'eventuale istanza manuale identificata dal file PID prima dell'avvio; richiede sudo. |
| `./status` | Mostra stato e dettagli di `scan-machine.service`, senza modificarlo e senza pager. Restituisce 0 se il servizio è attivo, un codice diverso da 0 negli altri casi. |
| `./stop` | Arresta il servizio conservando l'avvio al prossimo boot; richiede sudo. Se l'unità non è caricata, richiama il programma di arresto dello scanner manuale. |
| `./restart` | Arresta e riavvia il servizio, quindi ne mostra lo stato. Richiede sudo e servizio già installato; rilegge anche i parametri della scansione. |
| `./clean` | Esegue `scan_machines_clean.py` con l'ambiente Python del progetto: elimina tutti i dati di `SCN_work_unit_state`, conservando struttura e sequenza ID. Richiede lo scanner fermo. |

`start`, `stop` e `restart` richiedono automaticamente sudo quando necessario.
`clean` elimina lo storico senza chiedere conferma: usarlo solo quando si intende
svuotare la tabella. Per i dettagli vedere le sezioni seguenti.

## Avvio automatico del server

Da un terminale eseguire:

```sh
cd /home/master/scan-machine
./start
```

Lo script richiede sudo, installa `scan-machine.service` in `/etc/systemd/system`,
lo abilita al boot e lo avvia subito. Un eventuale scanner precedente identificato
tramite PID viene prima arrestato. Il servizio esegue `scan_machines_start.py`
come utente `master`, senza dipendere da login o terminali aperti. Usa il `.env`
del progetto e scrive in `logs/scan_machines.log`. In caso di errore riparte dopo
10 secondi. Il progetto deve rimanere in `/home/master/scan-machine`.

Per controllare lo stato: `./status` (oppure `systemctl status scan-machine.service`).
Per arrestare e riavviare la scansione: `./restart` (richiede sudo e servizio già installato).
Per arrestarlo: `./stop` (richiede sudo). Lo stop conserva l'avvio al prossimo boot;
per disabilitarlo usare `sudo systemctl disable --now scan-machine.service`.
Le modifiche all'unità richiedono di rieseguire `./start`; se il servizio è già
attivo, applicarle al processo con `sudo systemctl restart scan-machine.service`.


## Arresto della scansione

Per fermare il servizio usare `./stop`. Per uno scanner avviato manualmente
con scan_machines_start.py, quando il servizio è fermo:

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
