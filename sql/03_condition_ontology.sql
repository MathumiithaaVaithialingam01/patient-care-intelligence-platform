-- Condition ontology: one row per condition code, hand-built from the data.
-- is_clinical = Y for medical conditions, N for social or lifestyle context.
-- is_chronic = Y for long-term diseases that need ongoing care.
-- rows_in_data = how many times the code appears in the full source file.
CREATE TABLE IF NOT EXISTS condition_ontology (
    code          TEXT PRIMARY KEY,
    description   TEXT NOT NULL,
    category      TEXT NOT NULL,
    is_clinical   CHAR(1) NOT NULL CHECK (is_clinical IN ('Y', 'N')),
    is_chronic    CHAR(1) NOT NULL CHECK (is_chronic IN ('Y', 'N')),
    rows_in_data  INTEGER
);