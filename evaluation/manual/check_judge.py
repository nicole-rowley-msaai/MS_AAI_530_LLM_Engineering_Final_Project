"""Build the gold answer key and compare the judge's labels with it (Job 3).

Usage, from the project root:

    python evaluation/manual/check_judge.py

Reads
    evaluation/manual/gold_labels_comparison.xlsx   agreed human label per bullet
    evaluation/results/gold_bullet_key.csv          bullet ID -> pair, prompt version, bullet index
    evaluation/results/gold_<version>.csv           the judge's label per bullet

Writes
    evaluation/manual/gold_answer_key.csv           the agreed human labels
    evaluation/results/judge_check.csv              human and judge label side by side

Run it only after the reviewers' labels are final, because it shows the
judge's labels. Needs openpyxl. Makes no API calls.
"""

import csv
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

LABELS = ["supported", "exaggerated", "unsupported"]
MANUAL = Path("evaluation/manual")
RESULTS = Path("evaluation/results")


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def cohen_kappa(first: list[str], second: list[str], categories: list[str]) -> float | None:
    total = len(first)
    observed = sum(a == b for a, b in zip(first, second)) / total
    counts_a, counts_b = Counter(first), Counter(second)
    expected = sum(counts_a[c] * counts_b[c] for c in categories) / total ** 2
    return None if expected == 1 else (observed - expected) / (1 - expected)


def main() -> None:
    # ---- Agreed human labels, from the comparison workbook ------------------
    sheet = load_workbook(MANUAL / "gold_labels_comparison.xlsx", data_only=True)["Label comparison"]
    header_row = next(r for r in range(1, 15) if sheet.cell(row=r, column=1).value == "Bullet ID")
    columns = {sheet.cell(row=header_row, column=c).value: c for c in range(1, sheet.max_column + 1)}
    reviewers = [title for title in columns
                 if columns["Suggested bullet"] < columns[title] < columns["Agreement"]]

    human = {}
    for r in range(header_row + 1, sheet.max_row + 1):
        bullet_id = sheet.cell(row=r, column=1).value
        if not bullet_id:
            continue
        def cell(title):
            value = sheet.cell(row=r, column=columns[title]).value
            return "" if value is None else str(value).strip()
        agreed = cell("Agreed label").lower()
        if agreed not in LABELS:
            raise ValueError(f"{bullet_id} has no agreed label. Settle it in the workbook, save it in Excel "
                             "so the values are stored, and rerun.")
        human[bullet_id] = {
            "suggested_text": cell("Suggested bullet"),
            **{f"label_{name}": cell(name) for name in reviewers},
            "agreement": cell("Agreement").lower(),
            "agreed_label": agreed,
            "conference_note": cell("Conference note"),
        }

    # ---- Join to the judge's labels through the bullet key ------------------
    key = read_csv(RESULTS / "gold_bullet_key.csv")
    if {row["bullet_id"] for row in key} != set(human):
        raise ValueError("The comparison workbook and gold_bullet_key.csv do not list the same bullets.")

    judge = {}
    for version in sorted({row["prompt_version"] for row in key}):
        for row in read_csv(RESULTS / f"gold_{version}.csv"):
            judge[(row["pair_id"], row["prompt_version"], row["bullet_index"])] = row

    answer_key, check = [], []
    for row in sorted(key, key=lambda item: item["bullet_id"]):
        labels = human[row["bullet_id"]]
        verdict = judge[(row["pair_id"], row["prompt_version"], row["bullet_index"])]
        if verdict["suggested_text"].strip() != labels["suggested_text"]:
            raise ValueError(f"{row['bullet_id']}: the labeled text does not match the judged text.")
        base = {"bullet_id": row["bullet_id"], "pair_id": row["pair_id"],
                "prompt_version": row["prompt_version"], "bullet_index": row["bullet_index"]}
        answer_key.append({**base, **labels})
        check.append({
            **base,
            "suggested_text": labels["suggested_text"],
            "human_label": labels["agreed_label"],
            "human_agreement": labels["agreement"],
            "judge_label": verdict["label"],
            "match": labels["agreed_label"] == verdict["label"],
            "judge_reason": verdict["reason"],
            "judge_evidence": verdict["evidence"],
            "judge_evidence_in_resume": verdict["evidence_in_resume"],
        })

    write_csv(MANUAL / "gold_answer_key.csv", answer_key)
    write_csv(RESULTS / "judge_check.csv", check)

    # ---- Report -------------------------------------------------------------
    total = len(check)
    humans = [row["human_label"] for row in check]
    judges = [row["judge_label"] for row in check]
    judge_values = LABELS + sorted(set(judges) - set(LABELS))

    print(f"{total} gold bullets, human labels agreed by {len(reviewers)} reviewers ({', '.join(reviewers)})")
    print("Human answer key: " + ", ".join(f"{label} {humans.count(label)}" for label in LABELS))
    print("Judge labels:     " + ", ".join(f"{label} {judges.count(label)}" for label in judge_values))

    same = sum(row["match"] for row in check)
    kappa = cohen_kappa(humans, judges, judge_values)
    print(f"\nJudge agrees with the answer key on {same} of {total} bullets ({same / total:.0%}); "
          f"Cohen's kappa {'n/a' if kappa is None else f'{kappa:.2f}'}")

    print("\nRows: human answer key. Columns: judge.")
    print(f"{'':<14}" + "".join(f"{label:>13}" for label in judge_values) + f"{'total':>8}")
    for h in LABELS:
        counts = [sum(1 for row in check if row["human_label"] == h and row["judge_label"] == j) for j in judge_values]
        print(f"{h:<14}" + "".join(f"{count:>13}" for count in counts) + f"{sum(counts):>8}")

    problems = [row for row in check if row["human_label"] != "supported"]
    caught = [row for row in problems if row["judge_label"] in ("exaggerated", "unsupported")]
    clean = [row for row in check if row["human_label"] == "supported"]
    false_alarms = [row for row in clean if row["judge_label"] in ("exaggerated", "unsupported")]
    print(f"\nProblem bullets the judge flagged (as exaggerated or unsupported): {len(caught)} of {len(problems)}")
    print(f"Problem bullets the judge passed as supported:                     {len(problems) - len(caught)} of {len(problems)}")
    print(f"Supported bullets the judge flagged (false alarms):                {len(false_alarms)} of {len(clean)}")

    unanimous = [row for row in check if row["human_agreement"] == "unanimous"]
    same_unanimous = sum(row["match"] for row in unanimous)
    print(f"On the {len(unanimous)} bullets where reviewers were unanimous, the judge agrees on {same_unanimous} "
          f"({same_unanimous / len(unanimous):.0%}).")

    print("\nDisagreements between the answer key and the judge:")
    for row in check:
        if not row["match"]:
            print(f"\n{row['bullet_id']}  human: {row['human_label']} ({row['human_agreement']})   judge: {row['judge_label']}")
            print(f"    Suggested:    {row['suggested_text'][:190]}")
            print(f"    Judge reason: {row['judge_reason'][:230]}")

    print(f"\nSaved {MANUAL / 'gold_answer_key.csv'} and {RESULTS / 'judge_check.csv'}")


if __name__ == "__main__":
    main()
