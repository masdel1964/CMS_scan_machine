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

BLM_LS5.py è una base che restituisce UNKNOWN senza contattare la macchina.
scan_machines_start.py esegue le letture quando avviato esplicitamente.
