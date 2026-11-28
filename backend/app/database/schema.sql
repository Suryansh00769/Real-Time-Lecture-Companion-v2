CREATE TABLE IF NOT EXISTS lectures (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    video_path TEXT,
    slides_path TEXT,
    status VARCHAR(30) NOT NULL DEFAULT 'uploaded',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS transcripts (
    id SERIAL PRIMARY KEY,
    lecture_id INTEGER REFERENCES lectures(id),
    start_time DOUBLE PRECISION NOT NULL,
    end_time DOUBLE PRECISION NOT NULL,
    text TEXT NOT NULL,
    status VARCHAR(30) DEFAULT 'completed'
);

CREATE TABLE IF NOT EXISTS slide_events (
    id SERIAL PRIMARY KEY,
    lecture_id INTEGER REFERENCES lectures(id),
    slide_number INTEGER NOT NULL,
    start_time DOUBLE PRECISION NOT NULL,
    end_time DOUBLE PRECISION,
    confidence DOUBLE PRECISION
);
