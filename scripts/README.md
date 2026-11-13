<!--
Nome programma: README.md (scripts)
Data creazione: non disponibile
Data ultima modifica: 2026-11-13
Creatore: MaxDel & AI
Note: Sincronizzazioni e migrazione dei parametri macchina.
-->

# Sincronizzazione macchine

`sincro_machines.py` legge `public."PRD_work_unit"` nel database `portale`,
selezionando esclusivamente `is_connected IS TRUE`, e crea/aggiorna
`public."SCN_work_unit"` nel database `scanner`.

L'ID della macchina nel portale viene mantenuto come chiave primaria `id`.
Le nuove macchine vengono inserite. Le righe esistenti vengono aggiornate solo
se cambia codice, nome, reparto (`area_id`) o flag di collegamento. `synced_at` cambia solo quando
la riga viene inserita o modificata; le righe invariate non vengono riscritte.
Le macchine non più presenti tra quelle collegate vengono disabilitate senza
cancellarle, conservando tutti i parametri. Anche una sorgente vuota disabilita
tutte le macchine di destinazione. Un errore di lettura non modifica scanner;
le scritture sono eseguite in una sola transazione.

## Preparazione ed esecuzione

Tutti gli script `sincro_*.py` caricano automaticamente
`/home/master/scan-machine/.env`, indipendentemente dalla directory corrente,
tramite `sync_database.py`. Dipendenze: psycopg 3 e python-dotenv
(elencate in `requirements.txt`).

Configurare `PORTALE_DB_HOST`, `PORTALE_DB_PORT`, `PORTALE_DB_NAME`,
`PORTALE_DB_USER`, `PORTALE_DB_PASSWORD` e le corrispondenti `SCANNER_DB_*`.
Sono supportati anche `*_DB_CONNECT_TIMEOUT` e `*_DB_SSLMODE` opzionale.
`.env.example` contiene i nomi delle variabili senza password reali.
Le variabili già presenti nell'ambiente del processo hanno precedenza sul file.
Le password nel file possono essere racchiuse tra apici singoli; non viene
eseguita espansione `${...}`. Non è necessario eseguire `source .env`.

L'utente di portale deve poter leggere `PRD_work_unit`; quello di scanner deve
poter creare la tabella nello schema public e leggere/aggiornare i suoi record.

```sh
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_machines.py --dry-run
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_machines.py
```

L'anteprima legge soltanto la sorgente; non verifica i permessi di scrittura
su scanner. L'esecuzione normale crea la tabella se non esiste, senza modificare
lo schema di una tabella preesistente. Non vengono attivati servizi o scansioni.

## Parametri da compilare in scanner

Le nuove righe hanno protocol_id NULL e connection_options vuoto. Prima
creare il catalogo con `create_protocols.sql` e caricare i protocolli necessari,
ad esempio con `seed_protocol_opc_ua.sql`, tramite scripts/sync_database.py.

Compilare attraverso configure_machines.py:

- `protocol_id`: chiave esterna a SCN_protocols;
- `connection_options`: tutti i parametri del protocollo in un unico oggetto JSONB;
- `driver_name`: file che legge e interpreta i segnali macchina.

Host, port, username e password appartengono al JSON. Le vecchie colonne
protocol, host, port, endpoint, username e credential_ref non sono più usate.
Il sincronizzatore conserva protocol_id e connection_options già configurati,
senza importare parametri dal portale. is_connected indica la selezione nel
portale, non la raggiungibilità della macchina.

Dalla directory principale del progetto, consultare i campi e compilare la macchina:

```sh
.venv/bin/python configure_machines.py protocols OPC_UA
.venv/bin/python configure_machines.py set 3 --protocol OPC_UA --connection-options-file /percorso/parametri-blm.json
.venv/bin/python configure_machines.py show 3
```

Per completare solo la password o aggiornare alcuni parametri usare
`set 3 --merge-options-file /percorso/aggiornamento.json`: le altre chiavi
rimangono invariate. Il file contiene solo le chiavi da cambiare, non l'intera
riga macchina. Il risultato deve soddisfare tutti i campi obbligatori del
protocollo. `show` maschera i segreti; i comandi non verificano il collegamento
hardware. La guida completa del configuratore è nel [README principale](../README.md).

Per schemi preesistenti usare `migrate_machine_protocols.py`: senza argomenti
verifica in rollback, con `--apply` salva la migrazione atomica. Richiede lo
scanner fermo, conserva i dati e interrompe l'operazione su conflitti o protocolli
non presenti nel catalogo. Non avviare la sincronizzazione per eseguire la migrazione.
Dettagli ed esempi in [PROTOCOLS.md](../PROTOCOLS.md).

## Sincronizzazione stati

`sincro_states.py` legge tutti i record di `portale.public."PRD_state"` e
crea/aggiorna `scanner.public."SCN_state"`, mantenendo gli ID originali.
Copia `code`, `name`, `description`, `color`, `is_active`, `created_at` e
`updated_at`. Aggiorna solo le righe che differiscono, anche in presenza di
valori NULL; `synced_at` cambia solo per inserimenti e modifiche.
Gli stati eliminati dalla sorgente vengono disattivati senza cancellarli.
Una sorgente vuota disattiva tutti gli stati di destinazione.

La connessione usa il `.env` condiviso. Servono i permessi di lettura
su `PRD_state` e di creazione/aggiornamento su `SCN_state`.

```sh
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_states.py --dry-run
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_states.py
```


## Sincronizzazione reparti

`sincro_areas.py` legge tutti i record di `portale.public."PRD_area"` e
crea/aggiorna `scanner.public."SCN_area"`, mantenendo gli ID originali.
Copia `site_id`, `code`, `name`, `description`, `is_active`, `created_at` e
`updated_at`. Aggiorna solo le righe modificate; `synced_at` resta invariato
per le righe identiche. I reparti eliminati dalla sorgente vengono disattivati,
senza cancellarli. Una sorgente vuota disattiva tutti i reparti di destinazione.

La connessione usa il `.env` condiviso.
`site_id` conserva lo stabilimento del portale senza FK, perché non è presente
un'anagrafica stabilimenti locale. Non modifica le altre tabelle scanner.

```sh
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_areas.py --dry-run
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_areas.py
```


## Sincronizzazione stabilimenti

`sincro_sites.py` legge tutti i record di `portale.public.sites` e crea/aggiorna
`scanner.public."SCN_sites"`, mantenendo gli ID originali. Copia nome, indirizzo,
città, CAP, coordinate, indicazione sede principale, provincia e date originali,
conservando i tipi numerici e le date senza fuso orario della sorgente.
I nuovi record vengono inseriti; solo quelli modificati vengono aggiornati,
anche con valori NULL. `synced_at` non cambia per righe identiche.

La sorgente non contiene `is_active`: gli stabilimenti eliminati dal portale
restano nella destinazione senza essere cancellati o disattivati.
La connessione usa il `.env` condiviso. Scritture atomiche e lock dedicato,
come negli altri script. Nessuna modifica alle altre tabelle scanner.

```sh
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_sites.py --dry-run
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/sincro_sites.py
```


## Creazione iniziale del database completo

`create_scanner_database.py` crea il database indicato da `SCANNER_DB_NAME`
(default `scanner`) e tutte le sei tabelle: `SCN_protocols`, `SCN_sites`,
`SCN_area`, `SCN_state`, `SCN_work_unit` e `SCN_work_unit_state`, con sequenze,
indici, chiavi esterne e vincoli temporali. Riusa il DDL esistente del progetto.

```sh
/home/master/scan-machine/.venv/bin/python /home/master/scan-machine/scripts/create_scanner_database.py
```

Legge le credenziali `SCANNER_DB_*` tramite `sync_database.py`, con precedenza
alle variabili d'ambiente. Il ruolo deve già esistere e poter accedere al database
di manutenzione `postgres` (cambiabile con `--maintenance-db`), creare database
se necessario e creare gli oggetti nello schema public, inclusa `btree_gist`.
Precompila `SCN_protocols` e `SCN_state` con la copia dei dati presenti nello
scanner il 2026-11-13, contenuta in `seed_scanner_initial_data.sql`: un protocollo
(`OPC_UA`) e sette stati (`OFF`, `IDLE`, `RUNNING`, `SETUP`, `FAULT`,
`MAINTENANCE`, `UNKNOWN`). Conserva tutti i campi, inclusi ID, JSONB e date;
riallinea la sequenza del catalogo protocolli per i successivi inserimenti.
Schema e dati iniziali vengono salvati nella stessa transazione. Le altre
quattro tabelle restano vuote. La copia è statica e non richiede di collegarsi
al database originale durante la creazione.
Non crea utenti; per popolare le altre anagrafiche usare successivamente i
sincronizzatori. Non eseguire `seed_protocol_opc_ua.sql` dopo questa creazione:
il protocollo OPC_UA è già presente.

Se il database esiste, lo riusa; se una delle tabelle scanner è già presente,
si interrompe senza modificarla. Non è uno strumento di migrazione.
Le tabelle vengono create in una sola transazione: un errore annulla il DDL,
ma il database eventualmente appena creato rimane presente e vuoto, perché
PostgreSQL esegue `CREATE DATABASE` fuori transazione. L'errore restituisce codice 1.
