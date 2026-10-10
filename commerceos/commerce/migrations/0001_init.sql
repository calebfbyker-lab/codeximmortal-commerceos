CREATE TABLE rec (
    seq BIGSERIAL NOT NULL UNIQUE,
    tbl TEXT NOT NULL,
    id TEXT NOT NULL,
    body JSONB NOT NULL,
    PRIMARY KEY (tbl, id)
);
CREATE INDEX rec_scan ON rec (tbl, seq);
CREATE TABLE uniq (
    tbl TEXT NOT NULL,
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    id TEXT NOT NULL,
    PRIMARY KEY (tbl, name, value),
    FOREIGN KEY (tbl, id) REFERENCES rec (tbl, id)
);
