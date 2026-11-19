<!--
Nome programma: README.md (drivers)
Data creazione: non disponibile
Data ultima modifica: 2026-11-18
Creatore: MaxDel & AI
Note: Contratto driver e configurazione JSONB della BLM LS5.
-->

# Driver macchina

Ogni driver è un file Python in questa cartella, ad esempio `tornio.py`.
Il nome completo del file è memorizzato in `SCN_work_unit.driver_name`.
Il file deve esistere prima di poterlo assegnare tramite configure_machines.py.
Sono accettati nomi con lettere, numeri e underscore, inizianti per lettera;
non sono accettati percorsi o file esterni alla directory.

Il contratto è una funzione sincrona:

```python
def read_state(machine, states):
    # machine: dict con i parametri della riga SCN_work_unit.
    # states: lista di dict letti da SCN_state (id, code, name,
    #         description, color, is_active).
    # Leggere la macchina e mappare il risultato su uno degli stati disponibili.
    # Restituire l'id intero dello stato alternativo rilevato.
    # Se non si trova uno stato alternativo, restituire None: verrà usato UNKNOWN.
    # In caso di errore di comunicazione sollevare un'eccezione.
    return None
```

`driver_runtime.read_machine_state(connection, machine)` carica il driver,
legge SCN_state ed esegue la funzione, usando lo stato con codice `UNKNOWN` (stato sconosciuto) quando il driver restituisce
`None` o un valore che non identifica uno stato presente in tabella. L'ID di UNKNOWN
viene letto da SCN_state, senza fissarlo nel codice. Se UNKNOWN manca o è duplicato,
viene segnalato un errore di configurazione. Gli errori di esecuzione del driver
continuano a essere segnalati come eccezioni. Non scrive lo stato nel database. I driver devono applicare
un timeout alle comunicazioni e non avviare scansioni all'importazione.

Prima di caricare il driver, il runtime chiama `prepare_machine`: protocol_id
è obbligatorio, deve riferire un protocollo attivo e connection_options deve
soddisfare le regole del catalogo. Un parametro mancante è un errore di
configurazione, anche quando il driver è ancora una base che restituisce UNKNOWN.

Il driver riceve protocol_code e connection_options con i default applicati.
Usare `protocol_config.machine_connection_options(machine)` per ottenere una
copia dei parametri; un driver specifico può passare expected_protocol='OPC_UA'.
Non leggere host/port/username da vecchie colonne o password da variabili
esterne. Il timeout operativo deve provenire dal JSON/default del protocollo.
I nove driver macchina ancora predisposti non aprono connessioni e richiedono
l'implementazione dei segnali e della mappatura prima dell'uso hardware.

`BLM_LS5.py` legge MachineStatus(0), MachineStatus(1) e NumOfAlarms via OPC-UA
con lo stesso metodo del registratore LS5: risolve l'indice del namespace
`http://ewon.biz/Ewontags/`, crea `ua.NodeId(nome_tag, indice)` e legge i tre
attributi Value in una sola richiesta `client.uaclient.get_attributes`.
Ogni campione deve avere qualità Good; altrimenti la lettura segnala un errore.
Non occorre configurare i NodeId o un nodo array.

Configurare protocol_id con l'ID OPC_UA e tutti i parametri in
connection_options. Esempio (password fittizia):

```json
{"host": "10.6.0.24", "port": 48020, "auth_mode": "username_password", "username": "opcClient", "password": "SOSTITUIRE", "timeout": 2, "security_mode": "None", "security_policy": "None"}
```

Per compilare la connessione dalla directory principale del progetto:

```sh
.venv/bin/python configure_machines.py protocols OPC_UA
.venv/bin/python configure_machines.py set 3 --protocol OPC_UA --driver-name BLM_LS5.py --connection-options-file /percorso/parametri-blm.json
.venv/bin/python configure_machines.py show 3
```

Il file contiene l'oggetto JSON dell'esempio, con valori macchina reali.
`--merge-options-file` aggiorna soltanto le chiavi indicate; per esempio un file
con la sola password completa le credenziali senza riscrivere host e porta.
Tutti i parametri obbligatori devono essere validi prima del salvataggio.
La selezione del protocollo e i comandi del configuratore non eseguono il driver.

Il runtime carica il catalogo, applica i default e valida i parametri; passa al
driver anche protocol_code. Il driver costruisce opc.tcp://host:port seguito
dall'eventuale endpoint_path. Supporta autenticazione anonima, utente/password
nel JSON e certificato utente; per il canale protetto supporta Basic256Sha256
con Sign o SignAndEncrypt e certificato/chiave applicazione separati.
namespace_uri opzionale sostituisce il namespace Ewon predefinito.
Installare requirements.txt, incluso cryptography per le funzioni crittografiche.
password_env e security_string non sono più letti dal driver; compilare i nuovi
campi JSON. La migrazione conserva i riferimenti legacy senza risolverli.
La chiusura viene tentata anche dopo errori di configurazione client o lettura.
La qualità Bad o Uncertain viene rifiutata; il timeout vale per richiesta.
Per limiti della verifica certificati vedere [PROTOCOLS.md](../PROTOCOLS.md).

Per la LS5, con MachineStatus(0)=3, lo stato è IDLE senza allarmi e FAULT
con allarmi, indipendentemente dal valore di MachineStatus(1).
Gli altri casi seguono la tabella fornita. Gli ID sono risolti per codice dal
catalogo corrente. Segnali non interi o negativi, errori OPC-UA e codici mancanti
o duplicati nel catalogo vengono segnalati come errori.
Documentazione BLM aggiornata il 2026-11-11, MaxDel & AI.
scan_machines_start.py esegue le letture quando avviato esplicitamente.

`driver_esempio.py` predispone una sezione per ogni record del catalogo passato
al driver, inclusi stati aggiunti successivamente. L'area `STATE_RULES` contiene
le sezioni OFF, IDLE, RUNNING, SETUP, FAULT, MAINTENANCE e UNKNOWN del catalogo
letto il 2026-11-10. Gli ID sono sempre risolti dal catalogo corrente.
Per ogni stato configurare `enabled` e `conditions` (condizioni AND); i nuovi
codici rimangono disabilitati finché non viene aggiunta la relativa regola.
Gli stati inattivi non vengono selezionati dalle regole; UNKNOWN resta il fallback.

Implementare `read_machine_signals(machine, timeout_seconds)` con il protocollo
reale, timeout e chiusura delle risorse, restituendo una fotografia dei segnali
normalizzati. Il timeout passato proviene da connection_options.timeout. I nomi dei segnali proposti sono esempi, le regole sono inizialmente
disabilitate e nessuna comunicazione hardware è implementata. Segnali mancanti
non soddisfano le condizioni. Nessuna corrispondenza restituisce UNKNOWN; più
corrispondenze segnalano una configurazione ambigua. Gli errori di comunicazione
si propagano al chiamante. Per soglie, condizioni OR o altre logiche specifiche,
estendere `section_matches` in base alla documentazione della macchina.

`BLM_PIEGATUBI.py` legge autonomamente via OPC-UA gli stessi tre tag della LS5,
ma applica la tabella specifica della piegatrice: 0 UNKNOWN, 1 OFF,
2 e 6 FAULT, 3 e 5 IDLE, 7 e 8 SETUP, 9 MAINTENANCE. Con
MachineStatus(0)=4, MachineStatus(1)=1 indica SETUP e 2 RUNNING; gli
altri valori restituiscono UNKNOWN. I valori superiori a 9 restituiscono
UNKNOWN e NumOfAlarms non modifica lo stato.
