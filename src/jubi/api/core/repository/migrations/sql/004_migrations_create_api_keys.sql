CREATE TABLE IF NOT EXISTS api_keys (
    key_id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(user_id),
    api_key TEXT UNIQUE NOT NULL,
    created_on TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_on TIMESTAMPTZ
);