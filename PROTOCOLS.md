<!--
Nome programma: PROTOCOLS.md
Data creazione: 2026-11-11
Data ultima modifica: 2026-11-11
Creatore: MaxDel & AI
Note: Protocolli scanner, parametri JSONB, default, esempi e supporto dei driver.
-->

# Protocolli di comunicazione dello scanner

Aggiornare questo documento a ogni aggiunta o modifica di protocollo, parametri,
valori predefiniti e supporto dei driver. Gli esempi non contengono password reali.

## Modello dei dati

`SCN_protocols` definisce cosa compilare; `SCN_work_unit` conserva i valori macchina.

| Tabella / campo | Contenuto |
| --- | --- |
| SCN_protocols.id, code, name | Identificativo, codice univoco e nome del protocollo |
| SCN_protocols.description | Descrizione del protocollo |
| SCN_protocols.fields | Oggetto JSONB con definizioni, tipi e regole dei parametri |
| SCN_protocols.defaults | Oggetto JSONB con valori iniziali, senza credenziali macchina |
| SCN_protocols.is_active | Protocollo utilizzabile |
| SCN_work_unit.protocol_id | FK a SCN_protocols.id, opzionale finché non configurato |
| SCN_work_unit.connection_options | Unico JSONB con tutti i parametri, inclusa l'eventuale password |
| SCN_work_unit.driver_name | File che legge e interpreta i segnali macchina |

Non ci sono colonne separate per host, port, endpoint, username o credential_ref,
né una tabella separata per le password. Una FK impedisce riferimenti a protocolli
inesistenti e la cancellazione di protocolli assegnati. Le opzioni devono essere
un oggetto JSON; i valori interni sono validati dal programma.

### Convenzioni JSON e validazione

Ogni chiave di fields definisce un parametro con label, type, help_text,
display_order e storage. storage è sempre connection_options.nome_parametro.

- required: parametro obbligatorio;
- required_when: tutte le condizioni in AND; una lista ammette uno qualsiasi dei valori;
- options: valori ammessi;
- min, max, exclusive_min: limiti numerici;
- is_secret: valore da mascherare in output, senza cifratura nel database.

I tipi previsti sono string, integer, number, boolean, select, path e secret.
null e stringhe vuote indicano campi non compilati. La porta deve essere un
intero JSON, non una stringa e non un booleano; i numeri devono essere finiti.
I default vengono applicati solo alle chiavi mancanti: un null esplicito resta
null. Sono conservate eventuali chiavi aggiuntive specifiche del driver.

`protocol_config.py` carica il profilo, applica i default e valida i parametri.
Il configuratore lo usa prima di salvare; il runtime prima di invocare il driver.
La configurazione incompleta produce errore, non uno stato OFF o UNKNOWN.
La generazione automatica di un'interfaccia grafica dai campi non è implementata.

La password è memorizzata in chiaro nel JSONB della macchina, come concordato.
`configure_machines.py show` maschera i campi segreti, anche annidati; `***` è solo
una rappresentazione e non va risalvato come password. Per inserire credenziali
usare un file locale con accesso limitato, senza esporle nella cronologia shell.

## Percorso comune di lettura e revisione dei programmi

`protocol_config.prepare_machine(connection, machine)` è il punto comune di
preparazione: richiede protocol_id valido, carica il protocollo attivo, applica
i default e valida connection_options senza modificare il record originale.
`driver_runtime.read_machine_state` lo usa prima di caricare qualunque driver.
Anche un driver base richiede un protocollo assegnato: una configurazione mancante
non viene interpretata come UNKNOWN.

I driver ricevono protocol_code e connection_options già preparati. La funzione
`machine_connection_options` restituisce una copia del JSON e può controllare
il protocollo atteso; non legge colonne precedenti né credenziali dall'ambiente.
Il driver di esempio prende timeout dal JSONB/default del protocollo.

| Programmi / driver | Esito della revisione |
| --- | --- |
| protocol_config.py | Preparazione comune, default, validazione e mascheratura |
| driver_runtime.py | Preparazione obbligatoria prima della chiamata al driver |
| configure_machines.py | Catalogo, selezione protocollo, sostituzione/patch JSONB e segreti mascherati |
| scan_machines_start.py | Usa il runtime; riporta i nomi dei parametri mancanti senza valori segreti |
| scan_machines_clean.py | Usa direttamente la connessione database condivisa; non legge parametri macchina |
| scan_machines_stop.py | Gestisce soltanto il processo/PID, senza connessioni macchina |
| scripts/sincro_machines.py | Conserva protocol_id e connection_options; non importa parametri dal portale |
| scripts/sincro_areas.py, sincro_states.py, sincro_sites.py | Operano sulle anagrafiche tramite le connessioni database del .env |
| scripts/sync_database.py | Gestisce soltanto i database; i parametri industriali restano nel JSONB macchina |
| scripts/migrate_machine_protocols.py | Legge le vecchie colonne esclusivamente per trasferirle al nuovo schema |
| drivers/BLM_LS5.py | Comunicazione OPC-UA dai parametri JSONB e mappatura degli stati BLM |
| drivers/driver_esempio.py | Contratto JSONB e timeout configurato; comunicazione da implementare |
| ROBOTECO_SA1301A/B, SA1303, SA1304, SA1305A/B, SA1306 | Driver base senza lettura hardware, ritorno UNKNOWN dopo validazione runtime |
| BLM_PIEGATUBI.py, JUARISTI.py | Driver base senza lettura hardware, ritorno UNKNOWN dopo validazione runtime |

`ProtocolConfigurationError` contiene esclusivamente messaggi applicativi di
configurazione, senza valori riservati: lo scanner può riportarli nel log.
Per eccezioni di librerie o comunicazione continua a registrare soltanto il tipo
di errore. Una lettura fallita non genera osservazioni nello storico.

La revisione del 2026-11-11 ha verificato tutti i file Python del progetto e i
percorsi di esecuzione dei driver con client simulato. La validazione delle righe
macchina è stata eseguita in sola lettura; non costituisce una prova di connessione
hardware. Nessuna scansione o pulizia dello storico è necessaria per questi controlli.

## OPC_UA — OPC-UA client/server su TCP

Il profilo copre il collegamento opc.tcp. Non comprende PubSub, JWT, trasporti
alternativi o tutte le politiche dello standard. Il server deve supportare la
combinazione selezionata di autenticazione, modalità e politica di sicurezza.

### Parametri e default

Tutti i campi seguenti appartengono a connection_options:

| Parametro | Default | Significato e obbligatorietà |
| --- | --- | --- |
| host | null | IP o DNS obbligatorio, senza schema, porta o percorso; IPv6 senza parentesi |
| port | 4840 | Intero obbligatorio da 1 a 65535 |
| endpoint_path | stringa vuota | Percorso facoltativo, es. /UA/Server |
| auth_mode | anonymous | anonymous, username_password oppure certificate |
| username | null | Obbligatorio con username_password |
| password | null | Obbligatoria con username_password, campo riservato |
| timeout | 2 | Secondi per singola richiesta, numero positivo |
| security_mode | None | None, Sign oppure SignAndEncrypt |
| security_policy | None | None oppure Basic256Sha256 nel profilo attuale |
| client_certificate | null | Percorso certificato applicazione, necessario con Sign/SignAndEncrypt |
| client_private_key | null | Percorso chiave applicazione, necessario con Sign/SignAndEncrypt |
| server_certificate | null | Percorso certificato server atteso, facoltativo |
| application_uri | null | URI applicazione, coerente con il certificato se usato |
| user_certificate | null | Percorso certificato identità utente, necessario con auth_mode=certificate |
| user_private_key | null | Percorso chiave identità utente, necessario con auth_mode=certificate |
| namespace_uri | null | Namespace segnali facoltativo; dipende dal driver |

L'indirizzo viene costruito come opc.tcp://host:port seguito da endpoint_path;
per IPv6 il driver aggiunge le parentesi all'indirizzo. Il percorso, quando presente,
deve iniziare con / e non contenere spazi, query o frammenti. Il driver non legge
più un campo endpoint. Identificativi di nodi e tag sono specifici della macchina.

### Autenticazione e sicurezza

L'identità utente e il certificato dell'applicazione sono distinti. L'autenticazione
username_password usa i campi username/password; certificate usa user_certificate
e user_private_key. I certificati del canale sono client_certificate e
client_private_key e non sostituiscono automaticamente quelli utente.

Con security_mode=None è ammessa solo security_policy=None; Sign e SignAndEncrypt
richiedono Basic256Sha256 e i file applicazione. Il validatore controlla questi
vincoli e non esegue fallback a una modalità non protetta. None non protegge i
messaggi, Sign li firma e SignAndEncrypt aggiunge la cifratura.

I default anonymous e None/None sono valori iniziali semplici, non una verifica
di compatibilità della macchina. I percorsi dei certificati/chiavi si riferiscono
al filesystem dello scanner. Il server può richiedere l'autorizzazione del
certificato applicazione client. Non memorizzare il contenuto dei file nel catalogo.

Il driver usa il client python-opcua. Se server_certificate non è compilato,
la libreria ricava il certificato dagli endpoint del server: questo non equivale
a una verifica completa tramite un archivio di fiducia. Il profilo non implementa
un trust store, controlli di revoca o una validazione completa della catena.
I file e la compatibilità della sicurezza sono verificati dal client alla lettura.

### Esempio BLM_LS5

protocol_id è il riferimento al record OPC_UA, attualmente ID 1. Esempio del JSONB:

```json
{
  "host": "10.6.0.24",
  "port": 48020,
  "auth_mode": "username_password",
  "username": "opcClient",
  "password": "SOSTITUIRE_NELLA_CONFIGURAZIONE_MACCHINA",
  "timeout": 2,
  "security_mode": "None",
  "security_policy": "None"
}
```

Il driver costruisce opc.tcp://10.6.0.24:48020. Risolve l'indice del namespace
http://ewon.biz/Ewontags/ e legge insieme MachineStatus(0), MachineStatus(1) e
NumOfAlarms con client.uaclient.get_attributes e attributo Value. Accetta solo
qualità Good. namespace_uri permette di sostituire esplicitamente il namespace.
La mappatura degli stati di uscita è descritta in [drivers/README.md](drivers/README.md).

Esempio anonimo con un percorso endpoint (indirizzo illustrativo):

```json
{
  "host": "192.0.2.10",
  "port": 4840,
  "endpoint_path": "/UA/Server",
  "auth_mode": "anonymous",
  "timeout": 2,
  "security_mode": "None",
  "security_policy": "None"
}
```

Esempio di canale protetto con autenticazione utente anonima:

```json
{
  "host": "plc.example",
  "port": 4840,
  "auth_mode": "anonymous",
  "timeout": 5,
  "security_mode": "SignAndEncrypt",
  "security_policy": "Basic256Sha256",
  "client_certificate": "/percorso/certificati/scanner.der",
  "client_private_key": "/percorso/chiavi/scanner.pem",
  "server_certificate": "/percorso/certificati/server.der",
  "application_uri": "urn:example:scanner"
}
```

### Procedura di configurazione

Eseguire i comandi dalla directory `/home/master/scan-machine`. Gli ID delle
macchine dipendono dall'anagrafica; negli esempi 3 identifica la BLM_LS5.

1. Consultare protocolli disponibili, campi richiesti e configurazione attuale:

   ```sh
   .venv/bin/python configure_machines.py protocols
   .venv/bin/python configure_machines.py protocols OPC_UA
   .venv/bin/python configure_machines.py list
   .venv/bin/python configure_machines.py show 3
   ```

2. Preparare un file locale con il JSON completo dell'esempio BLM_LS5, sostituendo
   la password segnaposto. Il file contiene solo connection_options, senza
   protocol_id, driver_name o altri campi della riga macchina. Limitare l'accesso
   al file perché la password è in chiaro.

3. Salvare protocollo, driver e parametri in un'unica operazione:

   ```sh
   .venv/bin/python configure_machines.py set 3 --protocol OPC_UA --driver-name BLM_LS5.py --connection-options-file /percorso/parametri-blm.json
   ```

   `--protocol-id 1` è l'alternativa alla selezione per codice, non va combinato
   con `--protocol OPC_UA`. Il programma verifica file driver, protocollo attivo,
   parametri obbligatori, tipi e regole di compatibilità prima di salvare.

4. Consultare il risultato con `show 3`. Le password sono rappresentate da `***`;
   i campi non compilati restano null o vuoti. Non riutilizzare l'output mascherato
   come file di configurazione: `***` verrebbe salvato come password letterale.

### Sostituzione e aggiornamento parziale del JSON

| Operazione | Opzione | Effetto |
| --- | --- | --- |
| Sostituzione da testo | `--connection-options` | Sostituisce l'intero JSON, poi applica i default |
| Sostituzione da file | `--connection-options-file` | Come sopra, leggendo un file locale |
| Aggiornamento da testo | `--merge-options` | Conserva le chiavi esistenti non indicate |
| Aggiornamento da file | `--merge-options-file` | Come sopra, leggendo un file locale |

Per modificare solo il timeout o completare la password già mancante:

```sh
.venv/bin/python configure_machines.py set 3 --merge-options '{"timeout": 5}'
.venv/bin/python configure_machines.py set 3 --merge-options-file /percorso/password-blm.json
```

Il file del secondo comando può contenere soltanto:

```json
{
  "password": "SOSTITUIRE_CON_LA_PASSWORD_REALE"
}
```

I comandi sono esempi indipendenti. Se la password manca ancora, aggiornare solo
il timeout non basta: l'intera configurazione risultante deve essere valida.
Compilare prima tutti i parametri obbligatori o fornirli nella stessa patch.

L'unione agisce sulle chiavi di primo livello: un oggetto annidato viene
sostituito interamente. null azzera un valore, ma un campo obbligatorio non può
restare vuoto. I default completano soltanto le chiavi mancanti. Una patch vuota
non cancella il JSON. Aggiornamenti identici non riscrivono la riga.

Non combinare sostituzione e patch, due sorgenti per la stessa modalità oppure
patch e cambio di protocollo. Per cambiare protocollo fornire un JSON completo:
i parametri del precedente non vengono ereditati implicitamente.

Per rimuovere l'intera configurazione del collegamento:

```sh
.venv/bin/python configure_machines.py set 3 --clear protocol_id connection_options
```

Svuotare solo connection_options mantenendo il protocollo è consentito soltanto
se i suoi default soddisfano tutti i campi obbligatori; OPC_UA richiede almeno
host. Le modifiche al solo driver non richiedono di completare il collegamento.
I campi anagrafici, is_connected e synced_at restano invariati.

### Errori frequenti

| Messaggio / situazione | Intervento |
| --- | --- |
| `Parametro obbligatorio: password` | Inserire la password nel JSON con username_password |
| `Tipo non valido per port` | Usare un numero JSON, ad esempio 48020, senza virgolette |
| `Protocollo non trovato nel catalogo` | Consultare protocols e scegliere ID/codice esistente |
| Protocollo disattivato | Selezionare un protocollo attivo |
| security_mode e security_policy incompatibili | Usare None/None oppure una combinazione protetta prevista dal profilo |
| File opzioni non leggibile o JSON non valido | Controllare percorso, permessi e sintassi JSON |

I messaggi non includono i valori riservati. Le operazioni fallite vengono
annullate e restituiscono codice 1; il successo, anche senza modifiche, restituisce
0. I comandi del configuratore non contattano la macchina e non registrano stati.

### Supporto effettivo

BLM_LS5 usa tutti i campi sopra elencati, compresa la password nel JSONB e i
certificati separati. Le funzionalità crittografiche richiedono cryptography,
incluso in requirements.txt. I driver base delle altre macchine restano basi che
restituiscono UNKNOWN: il catalogo non implementa da solo la loro comunicazione.
Il runtime passa al driver anche protocol_code e i parametri validati con i default.

Le vecchie opzioni password_env/credential_ref non vengono risolte dal driver:
se migrate restano conservate, ma occorre compilare password nel JSON. Una
precedente security_string viene convertita nei campi separati dalla migrazione.

## Migrazione e verifiche

`create_protocols.sql` crea il catalogo; `seed_protocol_opc_ua.sql` inserisce il
profilo corrente senza sovrascrivere record già presenti. Eseguire gli SQL
tramite la connessione di scripts/sync_database.py, che carica il .env del progetto.

Per il vecchio schema SCN_work_unit, con scanner fermo:

```sh
.venv/bin/python scripts/migrate_machine_protocols.py
.venv/bin/python scripts/migrate_machine_protocols.py --apply
```

La prima esecuzione verifica tutto in una transazione annullata; --apply salva.
La migrazione aggiorna il profilo OPC_UA, trasferisce i parametri nel JSON e
associa il protocollo per codice. Confronta tutte le righe prima di eliminare
protocol, host, port, endpoint, username e credential_ref. I percorsi endpoint
sono conservati. Un conflitto, protocollo sconosciuto o dipendenza sulle colonne
impedisce l'operazione e causa rollback. Le password mancanti restano null e i
parametri anagrafici e lo storico non vengono modificati. Non apre connessioni
alle macchine. Su schema già migrato non ritrasferisce i parametri.

Il sincronizzatore conserva protocol_id e connection_options e crea le nuove
macchine con protocollo non assegnato e JSON vuoto. Creare prima SCN_protocols
per l'inizializzazione di un nuovo database.

Test senza hardware o database:

```sh
.venv/bin/python -m unittest discover -s tests -v
```

## Aggiunta di un protocollo

Aggiungere il record con fields/defaults coerenti e uno script riproducibile;
aggiornare questo documento con parametri, esempi, regole e limiti. Implementare
il driver e gli eventuali controlli specifici. Non descrivere una predisposizione
come supporto hardware già verificato. Aggiornare la data di ultima modifica.

## Riferimenti

- [OPC Foundation: modalità di sicurezza](https://reference.opcfoundation.org/specs/OPC-10000-2/4.8).
- [OPC Foundation: autenticazione utente](https://reference.opcfoundation.org/Core/Part2/v104/docs/5.2.3).
- [python-opcua: API client](https://python-opcua.readthedocs.io/en/latest/opcua.client.html).
- [python-opcua: esempio con cifratura](https://github.com/FreeOpcUa/python-opcua/blob/master/examples/client-with-encryption.py).
