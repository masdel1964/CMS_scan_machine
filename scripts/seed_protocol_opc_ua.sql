-- -----------------------------------------------------------------------------
-- Nome programma: seed_protocol_opc_ua.sql
-- Data creazione: 2026-11-11
-- Data ultima modifica: 2026-11-11
-- Creatore: MaxDel & AI
-- Note: Inserimento del profilo OPC_UA con campi dichiarativi e default senza credenziali.
-- -----------------------------------------------------------------------------
-- Eseguire tramite scripts/sync_database.py; transazione gestita dal chiamante.
-- Non sovrascrive protocolli esistenti: un codice duplicato causa rollback.
INSERT INTO public."SCN_protocols" (code, name, description, fields, defaults, is_active)
VALUES ('OPC_UA', 'OPC-UA',
    'OPC-UA client/server su opc.tcp; campi predisposti, supporto effettivo dipendente dal driver',
    '{
  "host": {
    "label": "Host",
    "type": "string",
    "storage": "connection_options.host",
    "display_order": 1,
    "help_text": "Indirizzo IP o nome DNS senza schema o porta.",
    "required": true
  },
  "port": {
    "label": "Porta TCP",
    "type": "integer",
    "storage": "connection_options.port",
    "display_order": 2,
    "help_text": "Porta TCP numerica, da 1 a 65535.",
    "required": true,
    "min": 1,
    "max": 65535
  },
  "endpoint_path": {
    "label": "Percorso endpoint",
    "type": "string",
    "required": false,
    "help_text": "Percorso opzionale, ad esempio /UA/Server; vuoto se non richiesto.",
    "storage": "connection_options.endpoint_path",
    "display_order": 3
  },
  "auth_mode": {
    "label": "Autenticazione utente",
    "type": "select",
    "storage": "connection_options.auth_mode",
    "display_order": 4,
    "help_text": "Identità utente distinta dal certificato applicazione.",
    "required": true,
    "options": [
      "anonymous",
      "username_password",
      "certificate"
    ]
  },
  "username": {
    "label": "Utente",
    "type": "string",
    "storage": "connection_options.username",
    "display_order": 5,
    "help_text": "Utente abilitato sul server.",
    "required": false,
    "required_when": {
      "auth_mode": "username_password"
    }
  },
  "password": {
    "label": "Password",
    "type": "secret",
    "storage": "connection_options.password",
    "display_order": 6,
    "help_text": "Password in chiaro nel JSONB macchina; mascherare in interfaccia e log.",
    "required": false,
    "required_when": {
      "auth_mode": "username_password"
    },
    "is_secret": true
  },
  "timeout": {
    "label": "Timeout richiesta (secondi)",
    "type": "number",
    "storage": "connection_options.timeout",
    "display_order": 7,
    "help_text": "Timeout per singola richiesta, non durata totale della lettura.",
    "required": true,
    "exclusive_min": 0
  },
  "security_mode": {
    "label": "Sicurezza messaggi",
    "type": "select",
    "storage": "connection_options.security_mode",
    "display_order": 8,
    "help_text": "Selezionare una modalità esposta dal server.",
    "required": true,
    "options": [
      "None",
      "Sign",
      "SignAndEncrypt"
    ]
  },
  "security_policy": {
    "label": "Politica di sicurezza",
    "type": "select",
    "storage": "connection_options.security_policy",
    "display_order": 9,
    "help_text": "None con modalità None; Basic256Sha256 per i profili protetti di questo catalogo.",
    "required": true,
    "options": [
      "None",
      "Basic256Sha256"
    ]
  },
  "client_certificate": {
    "label": "Certificato applicazione client",
    "type": "path",
    "storage": "connection_options.client_certificate",
    "display_order": 10,
    "help_text": "File PEM/DER sullo scanner; distinto dal certificato utente.",
    "required": false,
    "required_when": {
      "security_mode": [
        "Sign",
        "SignAndEncrypt"
      ]
    }
  },
  "client_private_key": {
    "label": "Chiave privata applicazione",
    "type": "path",
    "storage": "connection_options.client_private_key",
    "display_order": 11,
    "help_text": "Percorso locale della chiave privata; non il contenuto del file.",
    "required": false,
    "required_when": {
      "security_mode": [
        "Sign",
        "SignAndEncrypt"
      ]
    },
    "is_secret": true
  },
  "server_certificate": {
    "label": "Certificato server atteso",
    "type": "path",
    "storage": "connection_options.server_certificate",
    "display_order": 12,
    "help_text": "Certificato server verificato tramite un canale fidato; la verifica dipende dal client.",
    "required": false
  },
  "application_uri": {
    "label": "URI applicazione client",
    "type": "string",
    "storage": "connection_options.application_uri",
    "display_order": 13,
    "help_text": "Se configurato, deve essere coerente con il certificato applicazione.",
    "required": false
  },
  "user_certificate": {
    "label": "Certificato utente",
    "type": "path",
    "storage": "connection_options.user_certificate",
    "display_order": 14,
    "help_text": "Certificato dell’identità utente, quando auth_mode=certificate.",
    "required": false,
    "required_when": {
      "auth_mode": "certificate"
    }
  },
  "user_private_key": {
    "label": "Chiave privata utente",
    "type": "path",
    "storage": "connection_options.user_private_key",
    "display_order": 15,
    "help_text": "Chiave associata al certificato utente.",
    "required": false,
    "required_when": {
      "auth_mode": "certificate"
    },
    "is_secret": true
  },
  "namespace_uri": {
    "label": "Namespace segnali",
    "type": "string",
    "storage": "connection_options.namespace_uri",
    "display_order": 16,
    "help_text": "Opzionale e specifico del driver; non necessario per aprire la connessione.",
    "required": false
  }
}'::jsonb,
    '{
  "host": null,
  "port": 4840,
  "endpoint_path": "",
  "auth_mode": "anonymous",
  "username": null,
  "password": null,
  "timeout": 2,
  "security_mode": "None",
  "security_policy": "None",
  "client_certificate": null,
  "client_private_key": null,
  "server_certificate": null,
  "application_uri": null,
  "user_certificate": null,
  "user_private_key": null,
  "namespace_uri": null
}'::jsonb,
    true);
