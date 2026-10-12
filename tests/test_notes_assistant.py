"""Retrieval test: can search find ONE rare note among a patient's many notes?

Needs the index: python notes_assistant/build_index.py  (after source env.sh)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "notes_assistant"))
import search  # noqa: E402
import answer  # noqa: E402

# synthetic patient: 46 notes, only one is a gynecology admission (2020-12-19)
PATIENT = "f9aa1bd1-6273-2f88-c9c3-39f7b9c0c270"


def test_rare_gynecology_note_is_found():
    results = search.search_notes(PATIENT, "Was the patient ever admitted to a gynecology service?", k=3)
    assert any("Gynecology" in r["note_text"] for r in results)


def test_search_never_returns_another_patients_notes():
    results = search.search_notes(PATIENT, "reason for admission", k=5)
    assert results and all(r["patient_id"] == PATIENT for r in results)

NOTES = [{"note_text": "DISCHARGE NOTE. Admitted 2020-12-18, discharged 2020-12-19 (1 day)."}]


def test_citation_guard_rejects_a_note_that_was_not_given():
    ok, _ = answer.check_citations("Admitted for surgery. [2]", 1)
    assert not ok


def test_citation_guard_rejects_an_answer_with_no_citation():
    ok, _ = answer.check_citations("Admitted for surgery.", 1)
    assert not ok


def test_number_guard_accepts_dates_from_the_note():
    ok, _ = answer.check_numbers("Admitted 2020\u201112\u201118. [1]", "when?", NOTES)
    assert ok


def test_number_guard_rejects_a_wrong_date():
    ok, reason = answer.check_numbers("Admitted 2020-12-17. [1]", "when?", NOTES)
    assert not ok and "2020-12-17" in reason

def test_number_guard_ignores_visit_labels():
    ok, _ = answer.check_numbers("Visit 2: admitted 2020-12-18. [1]", "when?", NOTES)
    assert ok


def test_number_guard_still_rejects_a_wrong_count():
    ok, _ = answer.check_numbers("The patient had 2 visits. [1]", "when?", NOTES)
    assert not ok