"""Draw the first FDE chart from review_decisions (simulated data)."""
import os
import sys

import matplotlib
matplotlib.use("Agg")  # draw to a file, no window
import matplotlib.pyplot as plt
import psycopg2

VERSION = sys.argv[1] if len(sys.argv) > 1 else "v1"
OUT = f"docs/override_rate_{VERSION}.png"
BANDS = ["low", "medium", "high"]
ACTIONS = ["approve", "edit", "reject"]
COLORS = {"approve": "#4C9F70", "edit": "#E0A030", "reject": "#C0504D"}


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()

    cur.execute("""SELECT d.risk_band, r.action, count(*)
                   FROM draft_plans d
                   JOIN review_decisions r USING (index_encounter_id, draft_version)
                   WHERE d.draft_version = %s
                   GROUP BY 1, 2""", (VERSION,))
    counts = {(b, a): n for b, a, n in cur.fetchall()}

    cur.execute("""SELECT reject_reason, count(*) FROM review_decisions
                   WHERE draft_version = %s AND action = 'reject'
                   GROUP BY 1 ORDER BY 2 DESC""", (VERSION,))
    reasons = cur.fetchall()
    conn.close()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

    # Left: share of approve / edit / reject in each risk band
    bottoms = [0.0] * len(BANDS)
    totals = [sum(counts.get((b, a), 0) for a in ACTIONS) for b in BANDS]
    for a in ACTIONS:
        shares = [counts.get((b, a), 0) / t * 100 if t else 0
                  for b, t in zip(BANDS, totals)]
        ax1.bar(BANDS, shares, bottom=bottoms, color=COLORS[a], label=a)
        bottoms = [x + y for x, y in zip(bottoms, shares)]
    ax1.set_xticks(range(len(BANDS)))
    ax1.set_xticklabels([f"{b}\n(n={t})" for b, t in zip(BANDS, totals)])
    ax1.set_ylabel("% of drafts")
    ax1.set_title(f"What reviewers did, by risk band ({VERSION})")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, frameon=False)

    # Right: why drafts were rejected
    ax2.barh([r[0] for r in reasons][::-1], [r[1] for r in reasons][::-1],
             color=COLORS["reject"])
    ax2.set_xlabel("rejected drafts")
    ax2.set_title("Reject reasons")

    fig.suptitle("SIMULATED reviews, synthetic data. Not for clinical use.",
                 fontsize=9, color="gray")
    fig.tight_layout()
    os.makedirs("docs", exist_ok=True)
    fig.savefig(OUT, dpi=150, bbox_inches="tight")
    print("saved", OUT)


if __name__ == "__main__":
    main()