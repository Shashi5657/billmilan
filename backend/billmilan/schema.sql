CREATE TABLE IF NOT EXISTS users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    is_admin      boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash text PRIMARY KEY,
    user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS shops (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      uuid NOT NULL UNIQUE REFERENCES users ON DELETE CASCADE,
    gstin        text NOT NULL,
    name         text NOT NULL,
    last_read_at timestamptz  -- the queue serves the shop that has waited longest
);

-- A bill and also its place in the queue: waiting -> reading -> read or failed.
CREATE TABLE IF NOT EXISTS bills (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    shop_id      uuid NOT NULL REFERENCES shops ON DELETE CASCADE,
    month        date NOT NULL CHECK (extract(day FROM month) = 1),
    label        text NOT NULL,
    photo        bytea,           -- empty for a bill that was typed by hand
    photo_hash   text,
    state        text NOT NULL CHECK (state IN ('waiting', 'reading', 'read', 'failed')),
    attempts     int NOT NULL DEFAULT 0,
    next_try_at  timestamptz NOT NULL DEFAULT now(),
    locked_until timestamptz,     -- if a worker stops halfway, another one may take over after this
    error        text,
    fields       jsonb,           -- the text on the bill, as read or as corrected
    kept         boolean NOT NULL DEFAULT false,
    answer       text CHECK (answer IN ('same', 'different')),
    answer_for   text,            -- the bill in GSTR-2B that the answer is about
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (shop_id, month, photo_hash)  -- the same photo sent twice is stored once
);
CREATE INDEX IF NOT EXISTS bills_queue ON bills (next_try_at) WHERE state IN ('waiting', 'reading');

CREATE TABLE IF NOT EXISTS statements (
    shop_id uuid NOT NULL REFERENCES shops ON DELETE CASCADE,
    month   date NOT NULL,
    name    text NOT NULL,
    content text NOT NULL,
    PRIMARY KEY (shop_id, month)
);

-- One line for every request to the AI. No bill data in it.
CREATE TABLE IF NOT EXISTS ai_calls (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at            timestamptz NOT NULL DEFAULT now(),
    model         text NOT NULL,
    outcome       text NOT NULL,
    milliseconds  int NOT NULL,
    input_tokens  int NOT NULL,
    output_tokens int NOT NULL,
    needs_review  boolean  -- only for a photo that was read: did a check fail?
);
CREATE INDEX IF NOT EXISTS ai_calls_at ON ai_calls (at);

CREATE TABLE IF NOT EXISTS usage (
    key          text NOT NULL,
    window_start timestamptz NOT NULL,
    count        int NOT NULL,
    PRIMARY KEY (key, window_start)
);

-- ---------- each shop sees only its own rows ----------
-- Requests for a shop run as the role billmilan_shop. For that role, PostgreSQL adds these
-- conditions to every query by itself, so a forgotten WHERE can't show another shop's bills.
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'billmilan_shop') THEN
        CREATE ROLE billmilan_shop NOLOGIN;
    END IF;
END $$;
GRANT billmilan_shop TO CURRENT_USER;
GRANT USAGE ON SCHEMA public TO billmilan_shop;
GRANT SELECT, INSERT, UPDATE, DELETE ON bills, statements TO billmilan_shop;

ALTER TABLE bills ENABLE ROW LEVEL SECURITY;
ALTER TABLE statements ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS own_shop ON bills;
DROP POLICY IF EXISTS own_shop ON statements;
CREATE POLICY own_shop ON bills TO billmilan_shop
    USING (shop_id = nullif(current_setting('app.shop_id', true), '')::uuid);
CREATE POLICY own_shop ON statements TO billmilan_shop
    USING (shop_id = nullif(current_setting('app.shop_id', true), '')::uuid);
