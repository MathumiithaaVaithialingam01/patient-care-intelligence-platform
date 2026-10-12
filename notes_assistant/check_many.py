"""Wider check: run the last-3-visits summary for several patients.

Prints the guard result for each patient and writes a report that puts every
answer next to its source notes, so a person can compare them.
Run:  python notes_assistant/check_many.py [number_of_patients]
(after: source env.sh, and with GROQ_API_KEY set in the terminal)
"""
import random
import sys
from collections import Counter
from pathlib import Path

import answer
import search

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
SEED = 7  # same patients every run, so results can be compared over time
OUT = Path(__file__).resolve().parent / "index" / "check_summaries.md"  # not in Git


def main():
    search._load()
    counts = Counter(n["patient_id"] for n in search._meta)
    eligible = sorted(p for p, c in counts.items() if c >= 3)
    random.Random(SEED).shuffle(eligible)
    chosen = eligible[:N]
    note_by_id = {n["note_id"]: n for n in search._meta}

    lines = ["# Notes assistant: last-3-visits check", ""]
    passed = 0
    for pid in chosen:
        r = answer.answer(pid, "Summarize the last 3 visits.", recent=True)
        passed += 1 if r["ok"] else 0
        status = "PASS" if r["ok"] else "FLAGGED"
        print(f"{pid[:8]}  notes={counts[pid]:<3} guard={status}  {r['reason']}")
        lines += [
            f"## Patient {pid[:8]} ({counts[pid]} notes)",
            f"Guard: {status} ({r['reason']})",
            "",
            "**Answer**",
            "",
            r["answer"],
            "",
            "**Source notes**",
            "",
        ]
        for s in r["sources"]:
            lines += [f"[{s['label']}] {s['date']}", "```", note_by_id[s["note_id"]]["note_text"], "```", ""]

    OUT.write_text("\n".join(lines))
    print(f"\nguard passed {passed} of {len(chosen)}. Report: {OUT}")


if __name__ == "__main__":
    main()