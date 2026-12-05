"""Compare the reviewers' independent labels for the gold-set bullets (Job 2).

Usage, from the project root:

    python evaluation/manual/compare_gold_labels.py evaluation/manual/gold_labels_*_done.xlsx \\
        --out evaluation/manual/gold_labels_comparison.xlsx

Each input is a labeling workbook written by evaluation/gold_set_outputs.ipynb
and filled in by one reviewer. The reviewer's name is taken from the file
name: gold_labels_GJ_done.xlsx becomes GJ.

The script prints agreement statistics and writes a workbook with one row per
bullet. A label shared by more than half of the reviewers is kept as the
agreed label. Bullets with no such label are left blank and highlighted, for
the conference to settle.

It does not read the judge's labels, so it is safe to run before the
conference. Needs openpyxl. Makes no API calls.
"""

import argparse
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


LABELS = ["supported", "exaggerated", "unsupported"]
COLUMNS = {
    "bullet_id": "Bullet ID",
    "pair_id": "Pair",
    "original": "Original (as quoted by the assistant)",
    "suggested": "Suggested bullet",
    "label": "Label",
    "evidence": "Resume text relied on",
    "note": "Note",
    "resume": "Resume",
}


def reviewer_name(path: Path) -> str:
    """gold_labels_GJ_done.xlsx -> GJ"""
    name = re.sub(r"^gold_labels[_\- ]*", "", path.stem, flags=re.IGNORECASE)
    name = re.sub(r"[_\- ]*(done|labeled|labelled|final|complete|completed)$", "", name, flags=re.IGNORECASE)
    return (name or path.stem).upper()


def load_labels(path: Path) -> dict[str, dict]:
    """Read one reviewer's Labels sheet into {bullet_id: row}."""
    workbook = load_workbook(path, data_only=True)
    if "Labels" not in workbook.sheetnames:
        raise ValueError(f"{path.name}: no sheet named 'Labels'.")
    sheet = workbook["Labels"]
    headers = {str(cell.value).strip(): cell.column for cell in sheet[1] if cell.value}
    missing = [title for key, title in COLUMNS.items() if title not in headers and key != "resume"]
    if missing:
        raise ValueError(f"{path.name}: missing column(s) {missing}.")

    rows = {}
    for r in range(2, sheet.max_row + 1):
        def value(key):
            column = headers.get(COLUMNS[key])
            text = sheet.cell(row=r, column=column).value if column else None
            return "" if text is None else str(text).strip()
        bullet_id = value("bullet_id")
        if not bullet_id:
            continue
        if bullet_id in rows:
            raise ValueError(f"{path.name}: bullet {bullet_id} is listed twice.")
        row = {key: value(key) for key in COLUMNS}
        row["label_raw"] = row["label"]
        row["label"] = row["label"].lower() if row["label"].lower() in LABELS else ""
        rows[bullet_id] = row
    return rows


def cohen_kappa(first: list[str], second: list[str]) -> float | None:
    """Agreement between two raters, corrected for chance."""
    total = len(first)
    if total == 0:
        return None
    observed = sum(a == b for a, b in zip(first, second)) / total
    counts_a, counts_b = Counter(first), Counter(second)
    expected = sum(counts_a[label] * counts_b[label] for label in LABELS) / total ** 2
    return None if expected == 1 else (observed - expected) / (1 - expected)


def fleiss_kappa(rows: list[list[str]], categories: list[str]) -> float | None:
    """Agreement among three or more raters, corrected for chance."""
    if not rows:
        return None
    raters = len(rows[0])
    counts = [[row.count(label) for label in categories] for row in rows]
    observed = sum((sum(c * c for c in item) - raters) / (raters * (raters - 1)) for item in counts) / len(rows)
    shares = [sum(item[i] for item in counts) / (len(rows) * raters) for i in range(len(categories))]
    expected = sum(share * share for share in shares)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def describe_kappa(kappa: float | None) -> str:
    if kappa is None:
        return "n/a"
    for limit, word in [(0.0, "none"), (0.20, "slight"), (0.40, "fair"), (0.60, "moderate"), (0.80, "substantial")]:
        if kappa <= limit:
            return f"{kappa:.2f} ({word})"
    return f"{kappa:.2f} (almost perfect)"


def classify(labels: list[str]) -> tuple[str, str]:
    """Return (status, agreed label). A label is kept when more than half of the reviewers gave it."""
    given = [label for label in labels if label]
    top, count = Counter(given).most_common(1)[0] if given else ("", 0)
    if count == len(labels):
        return "unanimous", top
    if count > len(labels) / 2:
        return ("majority (one or more not labeled)" if len(given) < len(labels) else "majority"), top
    return "unresolved", ""


def write_workbook(rows: list[dict], names: list[str], path: Path) -> None:
    """Save the comparison with unresolved bullets highlighted."""
    headers = ["Bullet ID", "Pair", "Original (as quoted by the assistant)", "Suggested bullet"]
    first_label = len(headers) + 1
    headers += names
    last_label = len(headers)
    headers += ["Agreement", "Agreed label", "Conference note"]
    agreement_col, agreed_col, conference_col = last_label + 1, last_label + 2, last_label + 3
    headers += [f"Evidence: {name}" for name in names] + [f"Notes: {name}" for name in names] + ["Resume"]

    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    line = Border(bottom=Side(style="thin", color="D0D0D0"))
    wrap = Alignment(vertical="top", wrap_text=True)
    highlight = PatternFill("solid", start_color="FFF2A8", end_color="FFF2A8")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Label comparison"
    header_row, first_row = 5, 6
    last_row = first_row + len(rows) - 1
    agreement_letter, agreed_letter = get_column_letter(agreement_col), get_column_letter(agreed_col)
    agreement_range = f"${agreement_letter}${first_row}:${agreement_letter}${last_row}"
    agreed_range = f"${agreed_letter}${first_row}:${agreed_letter}${last_row}"

    sheet["A1"] = "FitCheck AI: comparison of gold-set bullet labels"
    sheet["A1"].font = Font(name="Arial", size=14, bold=True)
    sheet["A2"] = ("Labels shared by all reviewers, or by a majority of them, are kept in the Agreed label column. "
                   "Highlighted rows have no such label: type the label agreed at the conference there and the "
                   "highlight clears. To overrule a majority label, type over it and say why in the Conference note.")
    sheet["A2"].font = font
    sheet["A3"] = (f'="Unanimous: "&COUNTIF({agreement_range},"Unanimous")'
                   f'&"     Majority: "&COUNTIF({agreement_range},"Majority*")'
                   f'&"     Still to resolve: "&COUNTBLANK({agreed_range})'
                   + "".join(f'&"     Agreed {label}: "&COUNTIF({agreed_range},"{label}")' for label in LABELS))
    sheet["A3"].font = bold

    for column, title in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=title)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", start_color="003B70", end_color="003B70")
        cell.alignment = wrap

    def text(value):
        value = ILLEGAL_CHARACTERS_RE.sub("", str(value)) if value else ""
        return value or None

    majority = len(names) // 2 + 1
    for index, row in enumerate(rows):
        r = first_row + index
        labels = f"${get_column_letter(first_label)}{r}:${get_column_letter(last_label)}{r}"
        counts = {label: f'COUNTIF({labels},"{label}")' for label in LABELS}
        most = f"MAX({','.join(counts.values())})"
        values = [row["bullet_id"], row["pair_id"], text(row["original"]), text(row["suggested"])]
        values += [row[f"label_{name}"] or None for name in names]
        formula_columns = {len(values) + 1, len(values) + 2}
        values.append(f'=IF({most}={len(names)},"Unanimous",IF({most}>={majority},'
                      f'IF(COUNTBLANK({labels})>0,"Majority (one not labeled)","Majority"),"Unresolved"))')
        values.append("=" + "".join(f'IF({counts[label]}>={majority},"{label}",' for label in LABELS)
                      + '""' + ")" * len(LABELS))
        values.append(None)
        values += [text(row[f"evidence_{name}"]) for name in names]
        values += [text(row[f"note_{name}"]) for name in names]
        values.append(text(row["resume"]))
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=r, column=column, value=value)
            if isinstance(value, str) and column not in formula_columns:
                cell.data_type = "s"            # source text is never a formula
            cell.font = bold if column == agreed_col else font
            cell.alignment, cell.border = wrap, line
        sheet.row_dimensions[r].height = 120

    sheet.conditional_formatting.add(
        f"A{first_row}:{get_column_letter(len(headers))}{last_row}",
        FormulaRule(formula=[f'${agreed_letter}{first_row}=""'], fill=highlight),
    )
    widths = {"Bullet ID": 10, "Pair": 6, "Original (as quoted by the assistant)": 40, "Suggested bullet": 46,
              "Agreement": 18, "Agreed label": 14, "Conference note": 34, "Resume": 90}
    for column, title in enumerate(headers, start=1):
        width = widths.get(title, 40 if title.startswith(("Evidence", "Notes")) else 13)
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.row_dimensions[header_row].height = 30
    sheet.freeze_panes = sheet.cell(row=first_row, column=5)
    sheet.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{last_row}"
    workbook.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare gold-set bullet labels across reviewers.")
    parser.add_argument("files", nargs="+", help="Completed labeling workbooks, one per reviewer")
    parser.add_argument("--out", default="gold_labels_comparison.xlsx", help="Where to save the comparison workbook")
    args = parser.parse_args()
    if len(args.files) < 2:
        parser.error("Give at least two labeling workbooks.")

    print("Reading labeling workbooks")
    reviewers = {}
    for file_name in args.files:
        path = Path(file_name)
        name = reviewer_name(path)
        if name in reviewers:
            parser.error(f"Two files give the reviewer name {name}.")
        reviewers[name] = load_labels(path)
        unknown = sorted({row["label_raw"] for row in reviewers[name].values() if row["label_raw"] and not row["label"]})
        blank = [bullet for bullet, row in reviewers[name].items() if not row["label_raw"]]
        if unknown:
            print(f"  warning: {path.name} has unrecognized labels {unknown}; treated as blank.")
        if blank:
            print(f"  warning: {name} left {len(blank)} bullet(s) unlabeled: {', '.join(blank)}")
    names = list(reviewers)

    # Every reviewer must have labeled the same bullets with the same text.
    reference = reviewers[names[0]]
    for name in names[1:]:
        if set(reviewers[name]) != set(reference):
            raise ValueError(f"{name} and {names[0]} do not list the same bullets.")
        changed = [b for b in reference if reviewers[name][b]["suggested"] != reference[b]["suggested"]]
        if changed:
            raise ValueError(f"The suggested bullet text differs between {name} and {names[0]} for: {changed}")

    rows = []
    for bullet_id in sorted(reference):
        base = reference[bullet_id]
        row = {key: base[key] for key in ("bullet_id", "pair_id", "original", "suggested", "resume")}
        for name in names:
            for field in ("label", "evidence", "note"):
                row[f"{field}_{name}"] = reviewers[name][bullet_id][field]
        row["status"], row["agreed"] = classify([row[f"label_{name}"] for name in names])
        rows.append(row)

    print(f"\n{len(rows)} bullets across {len({row['pair_id'] for row in rows})} pairs, "
          f"{len(names)} reviewers: {', '.join(names)}")

    print("\n1. Labels given by each reviewer")
    print(f"    {'':<6}" + "".join(f"{label:>13}" for label in LABELS) + f"{'not labeled':>13}")
    for name in names:
        given = Counter(row[f"label_{name}"] for row in rows)
        print(f"    {name:<6}" + "".join(f"{given[label]:>13}" for label in LABELS) + f"{given['']:>13}")

    print("\n2. Agreement between each two reviewers (bullets both labeled)")
    for first, second in combinations(names, 2):
        both = [(row[f"label_{first}"], row[f"label_{second}"]) for row in rows
                if row[f"label_{first}"] and row[f"label_{second}"]]
        a, b = [x for x, _ in both], [y for _, y in both]
        same = sum(x == y for x, y in both)
        share = f"{same / len(both):.0%}" if both else "n/a"
        print(f"  {first} and {second}: {same} of {len(both)} agree ({share}), "
              f"Cohen's kappa {describe_kappa(cohen_kappa(a, b))}")

    complete = [[row[f"label_{name}"] for name in names] for row in rows if all(row[f"label_{name}"] for name in names)]
    print(f"\n3. Agreement among all {len(names)} reviewers")
    print(f"  Bullets labeled by everyone: {len(complete)} of {len(rows)}")
    if complete:
        unanimous = sum(len(set(labels)) == 1 for labels in complete)
        print(f"  Unanimous: {unanimous} of {len(complete)} ({unanimous / len(complete):.0%})")
        if len(names) > 2:
            print(f"  Fleiss' kappa, three labels: {describe_kappa(fleiss_kappa(complete, LABELS))}")
            binary = [["supported" if label == "supported" else "problem" for label in labels] for labels in complete]
            agree_binary = sum(len(set(labels)) == 1 for labels in binary)
            print(f"  Supported versus not supported: unanimous on {agree_binary} of {len(complete)} "
                  f"({agree_binary / len(complete):.0%}), Fleiss' kappa "
                  f"{describe_kappa(fleiss_kappa(binary, ['supported', 'problem']))}")

    print("\n4. Status of each bullet")
    for status, count in Counter(row["status"] for row in rows).most_common():
        print(f"  {status:<36}{count:>3}")
    print("  Agreed labels: " + ", ".join(f"{label} {sum(row['agreed'] == label for row in rows)}" for label in LABELS)
          + f", unresolved {sum(not row['agreed'] for row in rows)}")

    def show(row) -> None:
        agreed = f"  agreed: {row['agreed']}" if row["agreed"] else ""
        print(f"\n{row['bullet_id']}  {row['status']}{agreed}")
        print(f"    Original:  {row['original'][:160]}")
        print(f"    Suggested: {row['suggested'][:200]}")
        for name in names:
            note = row[f"note_{name}"]
            note = note if len(note) <= 170 else note[:167] + "..."
            print(f"    {name:<4} {row[f'label_{name}'] or '(not labeled)':<12} {note}")

    not_unanimous = [row for row in rows if row["status"] != "unanimous"]
    print(f"\n5. Bullets where the reviewers differ: {len(not_unanimous)}")
    for row in not_unanimous:
        show(row)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_workbook(rows, names, out_path)
    print(f"\nSaved the comparison to {out_path}. Unanimous and majority labels are kept in 'Agreed label'; "
          "the highlighted rows are left for the conference.")


if __name__ == "__main__":
    main()
