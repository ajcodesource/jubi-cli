CREATE TABLE IF NOT EXISTS status_history (
    transaction_id SERIAL PRIMARY KEY,
    job_id INT REFERENCES jobs(job_id),
    prev_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    date_change DATE NOT NULL

);