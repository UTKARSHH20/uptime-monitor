-- The uptime monitor schema.
--
-- Applied automatically the first time docker-compose creates its database
-- (mounted into docker-entrypoint-initdb.d), and by hand against Neon with:
--   psql "$DATABASE_URL" -f schema.sql
--
-- The rules this file has to keep, from the build spec ("The database"):
--   * timestamps are timestamptz and always UTC
--   * sites.url is unique
--   * every site_id is a foreign key with ON DELETE CASCADE, so deleting a site
--     leaves nothing behind
--   * checks is indexed on (site_id, checked_at desc), the query the latency
--     chart makes
--   * hourly_stats has a unique key on (site_id, hour) so the rollup upsert has
--     something to conflict on
--   * site_state.status is 'up' or 'down', never a free string, and
--     consecutive_failures cannot go negative

SET TIME ZONE 'UTC';

BEGIN;

-- ---------------------------------------------------------------------------
-- sites: the thing being checked. One row per URL you watch.
-- Night 0.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sites (
    id               bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url              text        NOT NULL UNIQUE,
    name             text        NOT NULL CHECK (length(btrim(name)) > 0),
    expected_status  smallint    NOT NULL DEFAULT 200 CHECK (expected_status BETWEEN 100 AND 599),
    interval_seconds integer     NOT NULL DEFAULT 60 CHECK (interval_seconds >= 10),
    is_active        boolean     NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- checks: the evidence. Every number on the dashboard comes from here.
-- Append only: rows are inserted by the worker and never updated, and the
-- retention job deletes them after 7 days.
-- Night 0.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS checks (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    site_id     bigint      NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    checked_at  timestamptz NOT NULL,
    ok          boolean     NOT NULL,
    status_code smallint    CHECK (status_code BETWEEN 100 AND 599),
    latency_ms  integer     CHECK (latency_ms IS NULL OR latency_ms >= 0),
    -- Free text: the failure kind (dns, timeout, tls, connection, status) and
    -- what the server said. Null on a successful check.
    error       text
);

-- The index the latency chart actually uses: newest checks for one site.
CREATE INDEX IF NOT EXISTS checks_site_id_checked_at_idx
    ON checks (site_id, checked_at DESC);

-- ---------------------------------------------------------------------------
-- site_state: the memory that stops repeat alerts. One row per site, updated in
-- place. Written by the state machine (nights 5-6), not by the worker.
-- The table is here because the schema is written in one go; its logic is not.
-- Night 0 schema, nights 5-6 logic.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS site_state (
    site_id              bigint      PRIMARY KEY REFERENCES sites (id) ON DELETE CASCADE,
    status               text        NOT NULL DEFAULT 'up' CHECK (status IN ('up', 'down')),
    consecutive_failures integer     NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
    last_change_at       timestamptz
);

-- ---------------------------------------------------------------------------
-- hourly_stats: the summary kept forever, so the raw table can stay small.
-- One row per site per hour, written by the rollup job (night 7).
-- The unique key is what the rollup upserts against.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS hourly_stats (
    site_id     bigint       NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    hour        timestamptz  NOT NULL,
    checks      integer      NOT NULL DEFAULT 0 CHECK (checks >= 0),
    failures    integer      NOT NULL DEFAULT 0 CHECK (failures >= 0),
    avg_latency numeric(8,2) CHECK (avg_latency IS NULL OR avg_latency >= 0),
    max_latency integer      CHECK (max_latency IS NULL OR max_latency >= 0),
    PRIMARY KEY (site_id, hour)
);

-- ---------------------------------------------------------------------------
-- alerts: the record of what was actually sent. Silence is the feature, so this
-- is how you prove an email went out.
-- sent_at is null until the send succeeds; attempts is the retry count, because
-- the state change is committed before the email is attempted and a failed send
-- is retried with backoff.
-- Night 6.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    site_id    bigint      NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    kind       text        NOT NULL CHECK (kind IN ('down', 'up')),
    created_at timestamptz NOT NULL DEFAULT now(),
    sent_at    timestamptz,
    attempts   integer     NOT NULL DEFAULT 0 CHECK (attempts >= 0)
);

-- Newest alerts first, for GET /sites/{id}/alerts and the retry query.
CREATE INDEX IF NOT EXISTS alerts_site_id_created_at_idx
    ON alerts (site_id, created_at DESC);

-- The retry query looks for unsent alerts, which is a tiny slice of the table.
CREATE INDEX IF NOT EXISTS alerts_unsent_idx
    ON alerts (created_at) WHERE sent_at IS NULL;

COMMIT;
