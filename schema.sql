PRAGMA foreign_keys = ON;

CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    age INTEGER,
    bio TEXT NOT NULL DEFAULT ''          -- Profiles: short description
);

CREATE TABLE messages (
    id INTEGER PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
    edited_at TIMESTAMP                   -- Edit and delete: set when a post is edited
);

-- Fictional accounts and posts for the campus board.
INSERT INTO users (username, password, age, bio) VALUES
    ('quail', 'acorn', 19, 'First-year. Usually at the Ath for tea.'),
    ('wren', 'thistle', 21, 'Econ major, organizes study groups.'),
    ('finch', 'poppy', 18, 'Intramural soccer and late-night Collins runs.');

-- Pagination: 120 generated sample posts (123 posts in all = 3 pages of 50).
WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 120)
INSERT INTO messages (sender_id, message, created_at)
SELECT (i % 3) + 1, 'Sample post #' || i, datetime('2026-11-01 08:00:00', '+' || (3 * i) || ' hours')
FROM n;

INSERT INTO messages (sender_id, message, created_at) VALUES
    (2, 'Anyone going to tea at the Ath?', '2026-11-23 12:10:00'),
    (1, 'See you there!', '2026-11-23 12:25:00'),
    (2, 'Meet by the Social Stairs at three.', '2026-11-23 13:05:00');
