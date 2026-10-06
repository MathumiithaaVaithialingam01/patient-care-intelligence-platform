"""Write one short fake discharge note per inpatient stay.

Every statement comes from a real row, and only uses facts known before
discharge (point-in-time). SIMULATED text, synthetic data.
Safe to re-run: notes are only rewritten if their text changed.
"""
import re

import psycopg2

SQL = """
SELECT e.encounter_id, e.patient_id,
       e.start_time::date AS admit_date,
       e.end_time::date   AS discharge_date,
       e.description      AS admission_type,
       e.reason_description,
       (SELECT string_agg(DISTINCT c.description, '; ' ORDER BY c.description)
          FROM conditions c
          JOIN condition_ontology o ON o.code = c.code
         WHERE c.encounter_id = e.encounter_id AND o.is_clinical = 'Y') AS stay_dx,
       (SELECT string_agg(DISTINCT c.description, '; ' ORDER BY c.description)
          FROM conditions c
          JOIN condition_ontology o ON o.code = c.code
         WHERE c.patient_id = e.patient_id
           AND o.is_chronic = 'Y'
           AND c.start_date <= e.end_time::date
           AND (c.stop_date IS NULL OR c.stop_date >= e.start_time::date)) AS chronic,
       (SELECT string_agg(DISTINCT c.description, '; ' ORDER BY c.description)
          FROM conditions c
          JOIN condition_ontology o ON o.code = c.code
         WHERE c.patient_id = e.patient_id
           AND o.is_clinical = 'Y' AND o.is_chronic = 'N'
           AND c.start_date <= e.end_time::date
           AND (c.stop_date IS NULL OR c.stop_date >= e.start_time::date)) AS other_active,
       v.prior_visits, v.prior_ed, v.prior_inpatient, v.last_inpatient_end
FROM encounters e
LEFT JOIN LATERAL (
    SELECT count(*) AS prior_visits,
           count(*) FILTER (WHERE p.encounter_class = 'emergency') AS prior_ed,
           count(*) FILTER (WHERE p.encounter_class = 'inpatient') AS prior_inpatient,
           (max(p.end_time) FILTER (WHERE p.encounter_class = 'inpatient'
                                      AND p.end_time <= e.start_time))::date
               AS last_inpatient_end
      FROM encounters p
     WHERE p.patient_id = e.patient_id
       AND p.encounter_id <> e.encounter_id
       AND p.start_time < e.start_time
       AND p.start_time >= e.start_time - interval '12 months'
) v ON true
WHERE e.encounter_class = 'inpatient'
ORDER BY e.encounter_id
"""


def clean(text):
    """Drop tags like (disorder) and squeeze repeated spaces."""
    if not text:
        return None
    text = re.sub(r"\s*\((disorder|finding|situation|procedure)\)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def build_note(r):
    (admit, discharge, adm_type, reason, stay_dx, chronic, other,
     prior, prior_ed, prior_ip, last_ip) = r
    days = (discharge - admit).days
    stay = f"{days} day" + ("" if days == 1 else "s")

    if last_ip:
        gap = (admit - last_ip).days
        last_line = f"Last earlier inpatient discharge: {last_ip} ({gap} days before this admission)."
    else:
        last_line = "No earlier inpatient stay in the 12 months before this admission."

    lines = [
        f"DISCHARGE NOTE (simulated). Admitted {admit}, discharged {discharge} ({stay}).",
        f"Admission type: {clean(adm_type) or 'inpatient admission'}.",
        f"Reason for admission: {clean(reason) or 'not recorded'}.",
        f"Diagnoses recorded this stay: {clean(stay_dx) or 'none recorded'}.",
        f"Chronic conditions active at the time: {clean(chronic) or 'none on record'}.",
        f"Other active clinical conditions: {clean(other) or 'none on record'}.",
        f"History, 12 months before admission: {prior} visits "
        f"({prior_ed} emergency, {prior_ip} inpatient). {last_line}",
    ]
    return "\n".join(lines)


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()

    changed = 0
    for row in rows:
        enc_id, pat_id, admit, discharge = row[0], row[1], row[2], row[3]
        text = build_note(row[2:4] + row[4:])
        cur.execute("""INSERT INTO clinical_notes
                       (note_id, encounter_id, patient_id, note_date, note_text)
                       VALUES (%s, %s, %s, %s, %s)
                       ON CONFLICT (note_id) DO UPDATE
                          SET note_text = EXCLUDED.note_text
                        WHERE clinical_notes.note_text IS DISTINCT FROM EXCLUDED.note_text""",
                    (f"N-{enc_id}", enc_id, pat_id, discharge, text))
        changed += cur.rowcount

    conn.commit()
    conn.close()
    print(f"inpatient stays: {len(rows)}, notes added or updated: {changed}")


if __name__ == "__main__":
    main()