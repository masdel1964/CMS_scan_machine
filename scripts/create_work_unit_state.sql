-- -----------------------------------------------------------------------------
-- Nome programma: create_work_unit_state.sql
-- Data creazione: 2026-11-09 (ricostruita dalla cronologia disponibile)
-- Data ultima modifica: 2026-11-10
-- Creatore: MaxDel & AI
-- Note: Creazione dello storico scanner con vincoli temporali e flag di trasferimento.
-- -----------------------------------------------------------------------------
-- Replica strutturale di portale.PRD_work_unit_state, senza dati.
-- area_id mantiene il valore del portale senza FK locale.
-- Eseguire solo per la prima creazione; non cancella tabelle esistenti.
BEGIN;

-- Operatori GiST per bigint: necessari al vincolo di esclusione degli intervalli.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Sequenza locale indipendente dagli ID dello storico del portale.
CREATE SEQUENCE public."SCN_work_unit_state_id_seq" AS bigint;

-- Colonne e vincoli replicano la tabella sorgente; le FK usano le anagrafiche SCN.
-- area_id conserva l’identità del reparto senza un riferimento al database portale.
CREATE TABLE public."SCN_work_unit_state" (
    "id" bigint DEFAULT nextval('"SCN_work_unit_state_id_seq"'::regclass) NOT NULL,
    "work_unit_id" bigint NOT NULL,
    "state_id" bigint NOT NULL,
    "area_id" bigint NOT NULL,
    "started_at" timestamp(0) with time zone NOT NULL,
    "ended_at" timestamp(0) with time zone,
    "last_observed_at" timestamp(0) with time zone NOT NULL,
    "source" character varying(20) NOT NULL,
    "quality" character varying(20) NOT NULL,
    "is_simulated" boolean DEFAULT false NOT NULL,
    "source_event_id" uuid,
    "created_at" timestamp(0) with time zone,
    "updated_at" timestamp(0) with time zone,
    "year" smallint GENERATED ALWAYS AS ((EXTRACT(year FROM (started_at AT TIME ZONE 'Europe/Rome'::text)))::smallint) STORED,
    "month" smallint GENERATED ALWAYS AS ((EXTRACT(month FROM (started_at AT TIME ZONE 'Europe/Rome'::text)))::smallint) STORED,
    "week" smallint GENERATED ALWAYS AS ((EXTRACT(week FROM (started_at AT TIME ZONE 'Europe/Rome'::text)))::smallint) STORED,
    is_transferred boolean NOT NULL DEFAULT false,
    CONSTRAINT "SCN_work_unit_state_pkey" PRIMARY KEY (id),
    CONSTRAINT "scn_unit_state_dates_check" CHECK (((ended_at IS NULL) OR (ended_at > started_at))),
    CONSTRAINT "scn_unit_state_no_overlap" EXCLUDE USING gist (work_unit_id WITH =, tstzrange(started_at, ended_at, '[)'::text) WITH &&),
    CONSTRAINT "scn_unit_state_observation_check" CHECK (((last_observed_at >= started_at) AND ((ended_at IS NULL) OR (last_observed_at <= ended_at)))),
    CONSTRAINT "scn_unit_state_quality_check" CHECK (((quality)::text = ANY ((ARRAY['DIRECT'::character varying, 'ESTIMATED'::character varying, 'MISSING'::character varying, 'SIMULATED'::character varying])::text[]))),
    CONSTRAINT "scn_unit_state_simulation_check" CHECK (((is_simulated = ((source)::text = 'SIMULATION'::text)) AND (is_simulated = ((quality)::text = 'SIMULATED'::text)))),
    CONSTRAINT "scn_unit_state_source_check" CHECK (((source)::text = ANY ((ARRAY['DRIVER'::character varying, 'MANUAL'::character varying, 'SYSTEM'::character varying, 'SIMULATION'::character varying])::text[]))),
    CONSTRAINT "scn_work_unit_state_source_event_id_unique" UNIQUE (source_event_id),
    CONSTRAINT "scn_work_unit_state_state_id_foreign" FOREIGN KEY (state_id) REFERENCES "SCN_state"(id) ON DELETE RESTRICT,
    CONSTRAINT "scn_work_unit_state_work_unit_id_foreign" FOREIGN KEY (work_unit_id) REFERENCES "SCN_work_unit"(id) ON DELETE RESTRICT
);

ALTER SEQUENCE public."SCN_work_unit_state_id_seq" OWNED BY public."SCN_work_unit_state".id;

CREATE INDEX scn_work_unit_state_work_unit_id_started_at_index ON public."SCN_work_unit_state" USING btree (work_unit_id, started_at);

CREATE INDEX scn_work_unit_state_area_id_started_at_index ON public."SCN_work_unit_state" USING btree (area_id, started_at);

CREATE UNIQUE INDEX scn_unit_state_one_open ON public."SCN_work_unit_state" USING btree (work_unit_id) WHERE (ended_at IS NULL);

-- Indice parziale dedicato alla selezione dei record ancora da trasferire.
CREATE INDEX scn_work_unit_state_pending_transfer ON public."SCN_work_unit_state" (id) WHERE is_transferred IS FALSE;

COMMENT ON COLUMN public."SCN_work_unit_state".is_transferred IS 'false: da trasferire al portale; true: trasferimento confermato';

COMMENT ON COLUMN public."SCN_work_unit_state".area_id IS 'ID reparto del portale; nessuna tabella reparti locale e nessuna FK cross-database';

-- Rende visibile la creazione solo dopo il completamento di tutti gli oggetti.
COMMIT;
