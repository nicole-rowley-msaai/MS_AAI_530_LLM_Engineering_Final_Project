"""Draw a blind spot-check sample of v3 bullets for hand labeling.

Usage, from the project root:

    python evaluation/manual/make_spot_check.py
    python evaluation/manual/make_spot_check.py --force    (redraw and overwrite)

The judge flagged 59 of the 144 bullets in results_v3.csv. This script draws
a fixed random sample of flagged and supported bullets, mixes them, and
writes one labeling workbook in the same layout as the gold-set workbooks.
One reviewer labels it. The judge's label, evidence, and reason are left
out, so the reviewer cannot tell which bullets were flagged. Bullets the
team has already seen with the judge's verdict are left out: near-copies of
gold-set bullets, and the few listed in ALREADY_SEEN.

Reads
    evaluation/results/results_v3.csv        the full v3 run
    evaluation/results/gold_v3.csv           gold-set bullets, to leave out near-copies
    data/test_set/pairs.csv                  resume and job posting text
    evaluation/manual/gold_labels_GJ.xlsx    blank gold workbook, used as the layout

Writes
    evaluation/manual/spot_check/spot_labels.xlsx
    evaluation/results/spot_bullet_key.csv   bullet ID -> pair, prompt version, bullet index

An existing workbook is kept unless --force is given. Needs openpyxl. Makes no API calls.
"""

import csv
import random
import sys
from collections import Counter
from copy import copy
from difflib import SequenceMatcher
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.worksheet.datavalidation import DataValidation

SEED = 530
FLAGGED_TO_DRAW = 24
SUPPORTED_TO_DRAW = 12
MAX_FLAGGED_PER_PAIR = 2

# Flagged bullets already shown to a reviewer with the judge's verdict,
# as (pair, bullet index). They are left out so every label is blind.
ALREADY_SEEN = {("P01", 0), ("P19", 3), ("P31", 1), ("P17", 2), ("P02", 0), ("P34", 3), ("P28", 2)}
GOLD_COPY_RATIO = 0.9   # a bullet this similar to a gold-set bullet counts as already seen

RESULTS = Path("evaluation/results/results_v3.csv")
GOLD = Path("evaluation/results/gold_v3.csv")
PAIRS = Path("data/test_set/pairs.csv")
LAYOUT = Path("evaluation/manual/gold_labels_GJ.xlsx")
WORKBOOK = Path("evaluation/manual/spot_check/spot_labels.xlsx")
KEY = Path("evaluation/results/spot_bullet_key.csv")


def read_csv(path: Path) -> list[dict]:
    csv.field_size_limit(10 ** 9)
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def clean(text: str) -> str:
    return ILLEGAL_CHARACTERS_RE.sub("", text or "")


# True when reviewers have already seen this bullet with the judge's verdict.
def already_seen(row: dict, gold: list[dict]) -> bool:
    if (row["pair_id"], int(row["bullet_index"])) in ALREADY_SEEN:
        return True
    text = row["suggested_text"].lower()
    return any(SequenceMatcher(None, text, g["suggested_text"].lower()).ratio() >= GOLD_COPY_RATIO
               for g in gold if g["pair_id"] == row["pair_id"])


# Choose the bullets. The same seed always gives the same sample.
def draw_sample(results: list[dict], gold: list[dict]) -> list[dict]:
    rng = random.Random(SEED)
    fresh = [r for r in results if not already_seen(r, gold)]
    print(f"{len(results) - len(fresh)} of {len(results)} bullets left out as already seen")
    flagged = [r for r in fresh if r["label"] != "supported"]
    supported = [r for r in fresh if r["label"] == "supported"]
    rng.shuffle(flagged)
    rng.shuffle(supported)

    chosen, per_pair = [], Counter()
    for row in flagged:
        if len(chosen) == FLAGGED_TO_DRAW:
            break
        if per_pair[row["pair_id"]] < MAX_FLAGGED_PER_PAIR:
            chosen.append(row)
            per_pair[row["pair_id"]] += 1
    chosen += supported[:SUPPORTED_TO_DRAW]

    # Group by pair so each resume is read once; random order inside a pair.
    rng.shuffle(chosen)
    chosen.sort(key=lambda r: r["pair_id"])
    for number, row in enumerate(chosen, start=1):
        row["bullet_id"] = f"S{number:02d}"
    return chosen


# Replace the data rows of a sheet, copying the look of its first data row.
def fill_sheet(sheet, rows: list[list]) -> None:
    styles = [copy(cell._style) for cell in sheet[2]]
    height = sheet.row_dimensions[2].height
    for r in range(2, sheet.max_row + 1):
        for cell in sheet[r]:
            cell.value = None
    for r, values in enumerate(rows, start=2):
        sheet.row_dimensions[r].height = height
        for c, value in enumerate(values, start=1):
            cell = sheet.cell(row=r, column=c, value=value)
            cell._style = copy(styles[c - 1])


def write_workbook(sample: list[dict], pairs: dict) -> None:
    workbook = load_workbook(LAYOUT)

    # Reword the two gold-set lines for a single reviewer.
    notes = workbook["Instructions"]
    notes["A1"] = "FitCheck AI: spot-check labeling sheet"
    notes["A2"] = "Reviewer:"
    notes["B2"] = "(your initials)"
    notes["B4"] = ("Label every row before you look at results_v3.csv, the bullet key, "
                   "or anything else that shows the judge's labels.")

    labels = workbook["Labels"]
    fill_sheet(labels, [
        [row["bullet_id"], row["pair_id"], clean(row["original_text"]), clean(row["suggested_text"]),
         None, None, None, clean(pairs[row["pair_id"]]["resume"])]
        for row in sample
    ])
    labels.data_validations.dataValidation = []
    choice = DataValidation(type="list", formula1='"supported,exaggerated,unsupported"', allow_blank=True)
    choice.add(f"E2:E{len(sample) + 1}")
    labels.add_data_validation(choice)

    pair_ids = sorted({row["pair_id"] for row in sample})
    fill_sheet(workbook["Pairs"], [
        [p, pairs[p]["job_title"], clean(pairs[p]["resume"]), clean(pairs[p]["job_posting"])]
        for p in pair_ids
    ])

    workbook.save(WORKBOOK)


def main() -> None:
    results = read_csv(RESULTS)
    pairs = {row["pair_id"]: row for row in read_csv(PAIRS)}
    sample = draw_sample(results, read_csv(GOLD))
    force = "--force" in sys.argv[1:]

    WORKBOOK.parent.mkdir(parents=True, exist_ok=True)
    if WORKBOOK.exists() and not force:
        print(f"Kept {WORKBOOK} (already exists)")
    else:
        write_workbook(sample, pairs)
        print(f"Wrote {WORKBOOK}")

    with open(KEY, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["bullet_id", "pair_id", "prompt_version", "bullet_index"],
                                lineterminator="\n")
        writer.writeheader()
        for row in sample:
            writer.writerow({key: row[key] for key in writer.fieldnames})

    print(f"\n{len(sample)} bullets from {len({r['pair_id'] for r in sample})} pairs. Key saved to {KEY}")


if __name__ == "__main__":
    main()
