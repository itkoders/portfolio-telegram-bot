-- PostgreSQL sxemasi. Bot ishga tushganda avtomatik yaratadi (IF NOT EXISTS).
-- Qo'lda ham ishlatish mumkin: Render -> Database -> Connect -> PSQL.

CREATE TABLE IF NOT EXISTS users (
    id          BIGINT PRIMARY KEY,
    first_name  TEXT,
    username    TEXT,
    joined_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS items (
    id           BIGSERIAL PRIMARY KEY,
    kind         TEXT NOT NULL,
    title        TEXT NOT NULL,
    description  TEXT,
    link         TEXT,
    media_type   TEXT,
    file_id      TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS items_kind_idx ON items (kind);

CREATE TABLE IF NOT EXISTS fsm (
    user_id  BIGINT PRIMARY KEY,
    step     TEXT,
    data     TEXT
);

CREATE TABLE IF NOT EXISTS required_channels (
    id          BIGSERIAL PRIMARY KEY,
    channel_id  TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    invite_link TEXT NOT NULL
);
