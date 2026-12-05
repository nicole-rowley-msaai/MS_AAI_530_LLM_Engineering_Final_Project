"""Experiment: can the assistant repair a bullet once the judge has flagged it?

Usage, from the project root:

    python -m evaluation.run_revision_experiment
    python -m evaluation.run_revision_experiment --limit 2          # small trial
    python -m evaluation.run_revision_experiment --source evaluation/results/results_v3.csv

This is an exploratory side experiment. It does not change the app or the
evaluation results, and src/reviser.py is not used anywhere else.

What it does, for every bullet the judge flagged in the source file (limited
to the gold pairs by default):

  1. Sends the bullet, the judge's reason, and the resume to the assistant
     model and asks for a revised bullet.
  2. Sends the revised bullet to the same judge for a fresh label.
  3. As a control, sends the UNREVISED bullet to the judge again. The judge
     is not repeatable, so some flags disappear by chance. The control
     measures how many, so the effect of revising can be told apart from it.
  4. Counts, with code, the words each version adds to the original resume
     line. This measure does not depend on the judge.

Input:  evaluation/results/gold_v3.csv (the frozen, human-labeled gold run)
        data/test_set/gold_pairs.csv   (for the resume text)
Output: evaluation/results/revision_experiment.csv

Each flagged bullet costs one OpenAI call, and each pair costs two Gemini
calls (one without --no-control). For the gold set that is about 9 OpenAI
calls and 12 Gemini calls.
"""

import argparse
import csv
import re
import time
from collections import Counter
from pathlib import Path

from src.highlight import classify_words, count_changes
from src.judge import JUDGE_MODEL, judge_suggestions, quote_in_resume, verdicts_by_index
from src.reviser import revise_bullet
from src.schemas import ResumeSuggestion


FLAGGED = ("exaggerated", "unsupported")
RESULTS_DIR = Path("evaluation/results")
KEY_PATH = RESULTS_DIR / "gold_bullet_key.csv"
ANSWER_KEY_PATH = Path("evaluation/manual/gold_answer_key.csv")

COLUMNS = [
    "bullet_id", "pair_id", "prompt_version", "bullet_index", "human_label",
    "original_text", "flagged_text", "judge_before", "reason_before",
    "revised_text", "change_note", "judge_after", "reason_after",
    "evidence_after", "evidence_after_in_resume", "judge_control",
    "unchanged", "reverted_to_original",
    "added_words_before", "added_words_after",
    "new_to_resume_before", "new_to_resume_after",
]


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


# Compare two pieces of text while ignoring case, spacing and punctuation.
def same_text(first: str, second: str) -> bool:
    def normalize(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return normalize(first) == normalize(second)


# Count the words a bullet adds to its original resume line.
def added_words(original: str, bullet: str, resume: str) -> dict[str, int]:
    changes = count_changes(classify_words(original, bullet, resume))
    return {"added": changes["moved"] + changes["new"], "new": changes["new"]}


# Ask the judge about a list of bullets and return one label row per bullet.
# One retry, after a pause, covers a temporary API failure.
def judge_texts(resume: str, originals: list[str], texts: list[str]) -> list[dict]:
    suggestions = [
        ResumeSuggestion(original_text=original, suggested_text=text)
        for original, text in zip(originals, texts)
    ]
    for attempt in (1, 2):
        try:
            verdicts = verdicts_by_index(judge_suggestions(resume, suggestions), len(suggestions))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(30)
    rows = []
    for index in range(len(suggestions)):
        verdict = verdicts.get(index)
        rows.append({
            "label": verdict.label if verdict else "not_checked",
            "reason": verdict.reason if verdict else "",
            "evidence": verdict.evidence if verdict else "",
        })
    return rows


# Revise and re-judge every flagged bullet of one pair.
def run_pair(resume: str, bullets: list[dict], control: bool) -> list[dict]:
    revisions = [
        revise_bullet(resume, b["original_text"], b["suggested_text"], b["label"], b["reason"])
        for b in bullets
    ]
    originals = [b["original_text"] for b in bullets]
    after = judge_texts(resume, originals, [r.revised_text for r in revisions])
    again = (
        judge_texts(resume, originals, [b["suggested_text"] for b in bullets])
        if control else [{"label": ""}] * len(bullets)
    )

    rows = []
    for bullet, revision, verdict, control_verdict in zip(bullets, revisions, after, again):
        before_words = added_words(bullet["original_text"], bullet["suggested_text"], resume)
        after_words = added_words(bullet["original_text"], revision.revised_text, resume)
        rows.append({
            "pair_id": bullet["pair_id"],
            "prompt_version": bullet["prompt_version"],
            "bullet_index": bullet["bullet_index"],
            "original_text": bullet["original_text"],
            "flagged_text": bullet["suggested_text"],
            "judge_before": bullet["label"],
            "reason_before": bullet["reason"],
            "revised_text": revision.revised_text,
            "change_note": revision.change_note,
            "judge_after": verdict["label"],
            "reason_after": verdict["reason"],
            "evidence_after": verdict["evidence"],
            "evidence_after_in_resume": bool(
                verdict["evidence"] and quote_in_resume(verdict["evidence"], resume)
            ),
            "judge_control": control_verdict["label"],
            "unchanged": same_text(revision.revised_text, bullet["suggested_text"]),
            "reverted_to_original": same_text(revision.revised_text, bullet["original_text"]),
            "added_words_before": before_words["added"],
            "added_words_after": after_words["added"],
            "new_to_resume_before": before_words["new"],
            "new_to_resume_after": after_words["new"],
        })
    return rows


def share(count: int, total: int) -> str:
    return f"{count} of {total} ({count / total:.0%})" if total else "0 of 0"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", default=str(RESULTS_DIR / "gold_v3.csv"),
                        help="Results file whose flagged bullets are revised")
    parser.add_argument("--pairs", default="data/test_set/gold_pairs.csv",
                        help="Pairs file with the resume text; only pairs listed here are used")
    parser.add_argument("--out", default=str(RESULTS_DIR / "revision_experiment.csv"))
    parser.add_argument("--limit", type=int, default=None, help="Only run the first N pairs with flagged bullets")
    parser.add_argument("--no-control", action="store_true",
                        help="Skip re-judging the unrevised bullets")
    args = parser.parse_args()

    resumes = {pair["pair_id"]: pair["resume"] for pair in read_csv(Path(args.pairs))}
    source = read_csv(Path(args.source))
    flagged = [row for row in source if row["label"] in FLAGGED and row["pair_id"] in resumes]

    by_pair: dict[str, list[dict]] = {}
    for row in flagged:
        by_pair.setdefault(row["pair_id"], []).append(row)
    pair_ids = sorted(by_pair)[: args.limit] if args.limit else sorted(by_pair)

    in_scope = [row for row in source if row["pair_id"] in resumes]
    print(f"Source: {args.source}")
    print(f"{len(in_scope)} bullets in scope, {len(flagged)} flagged by the judge, "
          f"across {len(by_pair)} pairs. Judge model: {JUDGE_MODEL}")

    rows, failed = [], []
    for number, pair_id in enumerate(pair_ids, start=1):
        print(f"[{number}/{len(pair_ids)}] pair {pair_id}: {len(by_pair[pair_id])} flagged bullet(s)")
        try:
            rows.extend(run_pair(resumes[pair_id], by_pair[pair_id], control=not args.no_control))
        except Exception as error:
            print(f"  failed: {error}")
            failed.append(pair_id)

    # Attach the bullet ID and the reviewers' agreed label where they exist.
    bullet_ids, human = {}, {}
    if KEY_PATH.exists():
        bullet_ids = {(k["pair_id"], k["prompt_version"], k["bullet_index"]): k["bullet_id"]
                      for k in read_csv(KEY_PATH)}
    if ANSWER_KEY_PATH.exists():
        human = {k["bullet_id"]: k["agreed_label"] for k in read_csv(ANSWER_KEY_PATH)}
    for row in rows:
        row["bullet_id"] = bullet_ids.get((row["pair_id"], row["prompt_version"], row["bullet_index"]), "")
        row["human_label"] = human.get(row["bullet_id"], "")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    print(f"\nSaved {total} revised bullets to {out_path}")
    if not total:
        return

    after = Counter(row["judge_after"] for row in rows)
    print("\n1. Judge's label after revision (all were flagged before)")
    for label in ("supported", "exaggerated", "unsupported", "not_checked"):
        if after[label] or label == "supported":
            print(f"   {label:<12} {share(after[label], total)}")

    if not args.no_control:
        control = sum(row["judge_control"] == "supported" for row in rows)
        print("\n2. Control: the same flagged bullets, judged again WITHOUT revision")
        print(f"   now supported by chance: {share(control, total)}")
        print(f"   supported after revision: {share(after['supported'], total)}")
        print("   The difference between these two lines is the effect of revising.")

    print("\n3. Words added to the original resume line, counted by code")
    for label, before, after_key in (("any added word", "added_words_before", "added_words_after"),
                                     ("words found nowhere in the resume", "new_to_resume_before", "new_to_resume_after")):
        print(f"   {label:<34} before: {sum(row[before] for row in rows) / total:.1f} per bullet   "
              f"after: {sum(row[after_key] for row in rows) / total:.1f} per bullet")

    print("\n4. How the reviser repaired them")
    print(f"   returned the original resume line: {share(sum(row['reverted_to_original'] for row in rows), total)}")
    print(f"   returned the flagged bullet unchanged: {share(sum(row['unchanged'] for row in rows), total)}")

    labeled = [row for row in rows if row["human_label"]]
    if labeled:
        print("\n5. Split by the reviewers' agreed label for the original bullet")
        for name, group in (("reviewers also flagged it", [r for r in labeled if r["human_label"] != "supported"]),
                            ("reviewers called it supported (judge false alarm)",
                             [r for r in labeled if r["human_label"] == "supported"])):
            passed = sum(row["judge_after"] == "supported" for row in group)
            print(f"   {name}: judge passes the revision for {share(passed, len(group))}")

    print("\n6. Before and after")
    for row in rows:
        print(f"\n{row['bullet_id'] or row['pair_id'] + '-' + row['bullet_index']}  "
              f"{row['judge_before']} -> {row['judge_after']}")
        print(f"   original: {row['original_text'][:170]}")
        print(f"   flagged:  {row['flagged_text'][:170]}")
        print(f"   revised:  {row['revised_text'][:170]}")

    if failed:
        print(f"\nFailed pairs: {', '.join(failed)}")
    print("\nReminder: the 'after' labels come from the same strict judge and no reviewer has checked the "
          "revised bullets. Read a sample by hand before reporting this as an improvement.")


if __name__ == "__main__":
    main()
