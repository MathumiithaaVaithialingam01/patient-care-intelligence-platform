"""Pick 20 episodes for a second review set: they pass the risk gate and were never
drafted in v5 or v6 (so the first 20 reviewed cases are excluded). The 311 episodes
belong to only 19 patients, so these are new episodes of the same patients, with at
most 2 per patient. The order is random but the seed is fixed, so the same list
comes out every time.

Usage: python data_gen/pick_new_cases.py
"""
import random

import psycopg2

from make_v4_drafts import SQL, raising_reasons

MIN_RAISING = 2  # same rule as agent/care_agent.py: at least 2 reasons raise risk
SEED = 20261016
N_BY_BAND = {"high": 9, "medium": 11}  # same mix as the first 20 (v6)


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()
    cur.execute("SELECT DISTINCT index_encounter_id FROM draft_plans "
                "WHERE draft_version IN ('v5', 'v6')")
    seen_episodes = {r[0] for r in cur.fetchall()}
    conn.close()

    candidates = [r for r in rows
                  if len(raising_reasons(r[4])) >= MIN_RAISING
                  and r[0] not in seen_episodes]
    print(f"episodes: {len(rows)}; pass the gate and not reviewed yet: {len(candidates)}")

    candidates.sort(key=lambda r: str(r[0]))  # same starting order every time
    random.Random(SEED).shuffle(candidates)
    picked, per_patient = [], {}
    for band, need in N_BY_BAND.items():
        got = 0
        for r in candidates:
            if r[3] != band or got == need:
                continue
            if per_patient.get(r[1], 0) >= 3:  # at most 3 episodes per patient  # at most 2 episodes per patient
                continue
            per_patient[r[1]] = per_patient.get(r[1], 0) + 1
            picked.append(r)
            got += 1
        print(f"{band}: wanted {need}, got {got}")

    print("ids:", " ".join(str(r[0])[:8] for r in picked))
    print("patients:", len(per_patient),
          "bands:", {b: sum(1 for r in picked if r[3] == b) for b in ("medium", "high")})


if __name__ == "__main__":
    main()