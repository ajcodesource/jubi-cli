CREATE TABLE IF NOT EXISTS jobs (
    job_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    company TEXT NOT NULL, 
    date_applied DATE NOT NULL, 
    status TEXT NOT NULL
);