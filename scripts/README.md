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

Le nuove righe hanno parametri di collegamento vuoti. Compilarli direttamente
in `SCN_work_unit` prima di utilizzarle per l'acquisizione:

- `protocol`: tipo di protocollo, ad esempio `OPC_UA` o `MODBUS_TCP`.
- `host`, `port`, `endpoint`: indirizzo e porta oppure endpoint completo.
- `username`: eventuale utente della macchina.
- `credential_ref`: riferimento a una credenziale gestita separatamente.
- `connection_options`: oggetto JSON per opzioni specifiche del protocollo.

Questi campi non vengono mai sovrascritti dallo script. Il protocollo non viene
inferito e non si importano parametri dalla configurazione di acquisizione esistente.
`is_connected` indica la selezione nel portale, non la raggiungibilità della macchina.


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
