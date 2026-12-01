CREATE TABLE submissions (
    response_id TEXT NOT NULL PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'received'
        CHECK (status IN ('received', 'under-review', 'accepted', 'not-accepted'))
);

CREATE TABLE submission_history (
    sequence INTEGER PRIMARY KEY,
    response_id TEXT NOT NULL REFERENCES submissions (response_id),
    status TEXT NOT NULL,
    changed_at TEXT
);

CREATE INDEX submission_history_by_response ON submission_history (response_id, sequence);

CREATE TRIGGER record_submission_received
AFTER INSERT ON submissions
BEGIN
    INSERT INTO submission_history (response_id, status, changed_at)
    VALUES (NEW.response_id, NEW.status, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER record_submission_status_change
AFTER UPDATE OF status ON submissions
WHEN OLD.status <> NEW.status
BEGIN
    INSERT INTO submission_history (response_id, status, changed_at)
    VALUES (NEW.response_id, NEW.status, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;
