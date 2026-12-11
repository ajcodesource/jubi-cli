CREATE TABLE IF NOT EXISTS resumes (
    resume_id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(user_id),
    file_name TEXT NOT NULL,
    uploaded_on TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resume_file BYTEA NOT NULL,
    resume_text TEXT NOT NULL
);