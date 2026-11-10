# Convenzioni permanenti del progetto scan-machine

Regola richiesta dall'utente il 2026-11-10. Creatore: MaxDel & AI.
Si applica ai file creati o modificati in questa directory e nelle sottodirectory,
compresi programmi Python, driver, script SQL e futuri script shell.
Non modificare file di terze parti, .venv, .git, log o cache per aggiungere metadati.

## Intestazione obbligatoria

Ogni nuovo programma deve avere in testa un commento con questi campi:

```text
Nome programma: nome_file.estensione
Data creazione: YYYY-MM-DD
Data ultima modifica: YYYY-MM-DD
Creatore: MaxDel & AI
Note: breve descrizione dello scopo e delle operazioni svolte
```

Usare il formato di commento del linguaggio (# per Python/shell, -- per SQL).
Mantenere l'eventuale shebang come prima riga e l'eventuale dichiarazione di
encoding Python nelle posizioni previste. Conservare la data di creazione e
aggiornare quella di ultima modifica a ogni cambiamento, inclusa documentazione.
Usare la data locale Europe/Rome. Non inventare date storiche: se ricostruite
indicarlo; se non determinabili scrivere “non disponibile”.

## Commenti dettagliati

- Documentare in italiano scopo, parametri, ritorni ed errori delle funzioni.
- Spiegare i passaggi significativi: validazione, accesso ai database,
  transazioni, lock, gestione dello storico, driver, fallback e gestione errori.
- Documentare limiti e parti ancora da implementare; non descrivere come
  operative funzioni che sono soltanto predisposte.
- Commentare le ragioni delle scelte e i comportamenti non ovvi, evitando
  commenti ripetitivi su semplici assegnazioni o istruzioni evidenti.
- Aggiornare commenti e README quando cambia il comportamento.

## Configurazione e verifiche

Tutti gli accessi ai database devono usare il .env del progetto tramite
scripts/sync_database.py. Non inserire credenziali in programmi, commenti,
documentazione o log. Le variabili d'ambiente hanno precedenza sul file.
Per modifiche solo documentali verificare sintassi e conservazione della logica;
non avviare scansioni o pulizie dei dati come verifica dei commenti.
