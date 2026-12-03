"""Compare the independent pair ratings of several reviewers (Job 1).

Usage, from the project root:

    python evaluation/compare_ratings.py ratings_GJ.csv ratings_nb.xlsx ratings_nr.csv
    python evaluation/compare_ratings.py evaluation/manual/ratings_*.csv \\
        --pairs data/test_set/pairs.csv --out evaluation/manual/ratings_comparison.csv

Each input is a CSV or Excel file with one row per pair and columns for the
pair ID, rating, flag, and note. Column names and capitalization may vary
("Pair" or "pair_id", "Data flag" or "flag", "Weak" or "weak"). The reviewer's
name is taken from the file name: ratings_GJ.csv becomes GJ.

The script prints agreement statistics and a list of pairs to discuss, and
writes one comparison row per pair. A rating shared by more than half of the
reviewers (all three, or two of three) is kept as the agreed rating. Pairs
with no such rating are left blank for the conference to settle.

Give --out a name ending in .xlsx to get a formatted workbook in which the
unresolved rows are highlighted; any other name gives a plain CSV. With
--pairs, the workbook also shows the full resume and job posting text beside
each job title, for in-depth review. The script never changes pairs.csv or
the reviewers' own files.

--rate-off-category-weak fills in "weak" where a reviewer flagged a pair as
off-category without rating it. Each such rating is marked in that reviewer's
note, because it was added after the ratings were compared.

--review PAIR=REASON marks a pair for further review. The row is highlighted
and the reason shown, even when a majority rating exists. Repeat the option
to mark several pairs.

Needs pandas and openpyxl. Makes no API calls.
"""

import argparse
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import pandas as pd


RATINGS = ["strong", "partial", "weak"]
FLAGS = ["garbled", "boilerplate", "off-category"]
ADJUSTED_MARK = "[Rated weak after the comparison: flagged off-category, originally not rated.]"

# Accepted spellings of each column name, compared in lowercase.
COLUMN_ALIASES = {
    "pair_id": {"pair_id", "pair", "pair id", "id"},
    "rating": {"rating", "match", "match rating"},
    "flag": {"flag", "data flag", "flags"},
    "note": {"note", "notes", "comment", "comments"},
}


def reviewer_name(path: Path) -> str:
    """ratings_GJ.csv -> GJ"""
    name = re.sub(r"^ratings?[_\- ]*", "", path.stem, flags=re.IGNORECASE)
    return (name or path.stem).upper()


def _find_table(raw: pd.DataFrame) -> pd.DataFrame | None:
    """Locate the header row in a sheet and return a table with standard column names."""
    for row_number in range(min(10, len(raw))):
        cells = [str(value).strip().lower() for value in raw.iloc[row_number]]
        mapping = {}
        for standard, aliases in COLUMN_ALIASES.items():
            for position, cell in enumerate(cells):
                if cell in aliases and position not in mapping.values():
                    mapping[standard] = position
                    break
        if "pair_id" in mapping and "rating" in mapping:
            table = raw.iloc[row_number + 1:, list(mapping.values())].copy()
            table.columns = list(mapping.keys())
            return table
    return None


def load_ratings(path: Path, sheet: str | None = None) -> pd.DataFrame:
    """Read one reviewer's file into columns pair_id, rating, flag, note."""
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=str)
        if sheet is not None:
            if sheet not in sheets:
                raise ValueError(f"{path.name}: no sheet named '{sheet}'. Found: {list(sheets)}")
            sheets = {sheet: sheets[sheet]}
        table, used = None, None
        for name, raw in sheets.items():
            table = _find_table(raw)
            if table is not None:
                used = name
                break
        if table is None:
            raise ValueError(f"{path.name}: no sheet has pair and rating columns.")
        if len(sheets) > 1:
            print(f"  note: {path.name} has sheets {list(sheets)}; using '{used}'.")
    else:
        raw = pd.read_csv(path, header=None, dtype=str, keep_default_na=False)
        table = _find_table(raw)
        if table is None:
            raise ValueError(f"{path.name}: could not find pair and rating columns.")

    for column in ("flag", "note"):
        if column not in table.columns:
            table[column] = ""

    table = table.fillna("").astype(str).apply(lambda column: column.str.strip())
    table = table[table["pair_id"].str.lower().ne("") & table["pair_id"].str.lower().ne("nan")]
    table["pair_id"] = table["pair_id"].str.upper()

    duplicates = table["pair_id"][table["pair_id"].duplicated()].tolist()
    if duplicates:
        raise ValueError(f"{path.name}: pair IDs listed more than once: {duplicates}")

    table["rating_raw"] = table["rating"]
    table["rating"] = table["rating"].str.lower().where(table["rating"].str.lower().isin(RATINGS), "")
    table["flag"] = [normalize_flag(flag, note) for flag, note in zip(table["flag"], table["note"])]
    return table[["pair_id", "rating", "rating_raw", "flag", "note"]].reset_index(drop=True)


def normalize_flag(flag: str, note: str) -> str:
    """Map a flag to garbled, boilerplate, off-category, other, or blank."""
    flag = flag.strip().lower().replace("_", "-").replace("off category", "off-category")
    if not flag or flag in ("nan", "none", "no", "no flag"):
        return ""
    if flag in FLAGS:
        return flag
    # A bare mark such as "X": look for the reason in the note.
    note = note.lower().replace("off category", "off-category")
    for known in FLAGS:
        if known in note:
            return known
    return "other"


def cohen_kappa(first: list[str], second: list[str]) -> float | None:
    """Agreement between two raters, corrected for chance."""
    total = len(first)
    if total == 0:
        return None
    observed = sum(a == b for a, b in zip(first, second)) / total
    counts_a, counts_b = Counter(first), Counter(second)
    expected = sum(counts_a[label] * counts_b[label] for label in RATINGS) / total ** 2
    return None if expected == 1 else (observed - expected) / (1 - expected)


def fleiss_kappa(rows: list[list[str]]) -> float | None:
    """Agreement among three or more raters, corrected for chance."""
    if not rows:
        return None
    raters = len(rows[0])
    counts = [[row.count(label) for label in RATINGS] for row in rows]
    per_item = [(sum(c * c for c in item) - raters) / (raters * (raters - 1)) for item in counts]
    observed = sum(per_item) / len(rows)
    shares = [sum(item[index] for item in counts) / (len(rows) * raters) for index in range(len(RATINGS))]
    expected = sum(share * share for share in shares)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def describe_kappa(kappa: float | None) -> str:
    if kappa is None:
        return "n/a"
    for limit, word in [(0.20, "slight"), (0.40, "fair"), (0.60, "moderate"), (0.80, "substantial")]:
        if kappa <= limit:
            return f"{kappa:.2f} ({word})"
    return f"{kappa:.2f} (almost perfect)"


def classify(ratings: list[str]) -> tuple[str, str]:
    """Return (status, agreed rating) for one pair.

    A rating is kept when more than half of the reviewers gave it.
    """
    given = [rating for rating in ratings if rating]
    top, count = Counter(given).most_common(1)[0] if given else ("", 0)
    if count == len(ratings):
        return "unanimous", top
    if count > len(ratings) / 2:
        if len(given) < len(ratings):
            return "majority (one or more not rated)", top
        return "majority", top
    return "unresolved", ""


def write_workbook(comparison: pd.DataFrame, names: list[str], path: Path) -> None:
    """Save the comparison as a formatted workbook with unresolved rows highlighted."""
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.utils import get_column_letter

    def text(value):
        """Clean text for a cell; blank becomes an empty cell."""
        value = ILLEGAL_CHARACTERS_RE.sub("", str(value)) if value is not None else ""
        return value[:32000] or None

    has_pairs = "job_title" in comparison.columns
    has_text = has_pairs and {"resume", "job_posting"} <= set(comparison.columns)
    headers = ["Pair"]
    if has_pairs:
        headers += ["Job posting"]
        headers += ["Resume details", "Job posting details"] if has_text else []
        headers += ["Match type", "Gold"]
    first_rating = len(headers) + 1
    headers += names
    last_rating = len(headers)
    headers += ["Agreement", "Agreed rating", "Further review", "Flags"]
    headers += [f"Notes: {name}" for name in names]
    agreement_col, agreed_col, review_col = last_rating + 1, last_rating + 2, last_rating + 3

    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    thin = Side(style="thin", color="D0D0D0")
    highlight = PatternFill("solid", start_color="FFF2A8", end_color="FFF2A8")

    wb = Workbook()
    ws = wb.active
    ws.title = "Rating comparison"

    header_row, first_row = 5, 6
    last_row = first_row + len(comparison) - 1
    agreement_letter = get_column_letter(agreement_col)
    agreed_letter = get_column_letter(agreed_col)
    agreement_range = f"${agreement_letter}${first_row}:${agreement_letter}${last_row}"
    agreed_range = f"${agreed_letter}${first_row}:${agreed_letter}${last_row}"
    review_letter = get_column_letter(review_col)
    review_range = f"${review_letter}${first_row}:${review_letter}${last_row}"

    ws["A1"] = "FitCheck AI: comparison of pair ratings"
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    ws["A2"] = ("Ratings shared by all reviewers, or by a majority of them, are kept in the Agreed rating column. "
                "Highlighted rows need attention: either no rating is shared by a majority, or the pair is marked in the "
                "Further review column. Type the agreed rating, or clear the Further review cell once it is settled, "
                "and the highlight clears."
                + (" Resume and job posting texts are complete: widen a row, or select the cell and read it in the formula bar."
                   if has_text else ""))
    ws["A2"].font = font
    ws["A3"] = (f'="Unanimous: "&COUNTIF({agreement_range},"Unanimous")'
                f'&"     Majority: "&COUNTIF({agreement_range},"Majority*")'
                f'&"     Highlighted for attention: "'
                f'&SUMPRODUCT(--((({agreed_range}="")+({review_range}<>""))>0))')
    ws["A3"].font = bold

    for column, title in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=column, value=title)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", start_color="003B70", end_color="003B70")
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    majority = len(names) // 2 + 1
    for index, (_, row) in enumerate(comparison.iterrows()):
        r = first_row + index
        ratings = f"${get_column_letter(first_rating)}{r}:${get_column_letter(last_rating)}{r}"
        counts = {label: f'COUNTIF({ratings},"{label}")' for label in RATINGS}
        most = f"MAX({','.join(counts.values())})"
        values = [row["pair_id"]]
        if has_pairs:
            values += [text(row["job_title"])]
            values += [text(row["resume"]), text(row["job_posting"])] if has_text else []
            values += [row["match_type"].replace("_", " "),
                       "gold" if str(row["gold"]).lower() == "true" else None]
        values += [row[f"rating_{name}"] or None for name in names]
        values.append(
            f'=IF({most}={len(names)},"Unanimous",IF({most}>={majority},'
            f'IF(COUNTBLANK({ratings})>0,"Majority (one not rated)","Majority"),"Unresolved"))'
        )
        values.append("=" + "".join(f'IF({counts[label]}>={majority},"{label}",' for label in RATINGS)
                      + '""' + ")" * len(RATINGS))
        values.append(text(row.get("further_review", "")))
        flags = [f"{name}: {row[f'flag_{name}']}" for name in names if row[f"flag_{name}"]]
        values.append("; ".join(flags) or None)
        values += [text(row[f"note_{name}"]) for name in names]
        for column, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=column, value=value)
            # Keep text that happens to start with "=" from being read as a formula.
            if isinstance(value, str) and column not in (agreement_col, agreed_col):
                cell.data_type = "s"
            cell.font = bold if column in (agreed_col, review_col) else font
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(bottom=thin)
        # A fixed height keeps rows compact; widen a row or use the formula bar to read a full text.
        ws.row_dimensions[r].height = 120 if has_text else 60

    # Highlight rows with no agreed rating, and rows marked for further review.
    data_range = f"A{first_row}:{get_column_letter(len(headers))}{last_row}"
    ws.conditional_formatting.add(
        data_range,
        FormulaRule(formula=[f'OR(${agreed_letter}{first_row}="",${review_letter}{first_row}<>"")'], fill=highlight),
    )

    widths = {"Pair": 7, "Job posting": 30, "Resume details": 70, "Job posting details": 70,
              "Match type": 14, "Gold": 7, "Agreement": 22,
              "Agreed rating": 14, "Further review": 36, "Flags": 24}
    for column, title in enumerate(headers, start=1):
        width = widths.get(title, 46 if title.startswith("Notes") else 10)
        ws.column_dimensions[get_column_letter(column)].width = width
    ws.row_dimensions[header_row].height = 22
    ws.freeze_panes = ws.cell(row=first_row, column=3 if has_pairs else 2)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{last_row}"
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare pair ratings across reviewers.")
    parser.add_argument("files", nargs="+", help="Rating files (CSV or Excel), one per reviewer")
    parser.add_argument("--pairs", help="Optional pairs.csv, to add job title, match type, and gold flag")
    parser.add_argument("--sheet", help="Excel sheet name to read (default: first sheet with rating columns)")
    parser.add_argument("--out", default="ratings_comparison.xlsx",
                        help="Where to save the comparison (.xlsx for a highlighted workbook, or .csv)")
    parser.add_argument("--rate-off-category-weak", action="store_true",
                        help="Where a reviewer flagged a pair off-category and gave no rating, count it as weak")
    parser.add_argument("--review", action="append", default=[], metavar="PAIR=REASON",
                        help="Mark a pair for further review, for example --review \"P01=One reviewer did not rate\". "
                             "May be given more than once.")
    parser.add_argument("--details", action="store_true",
                        help="Also print every pair that was settled by majority")
    args = parser.parse_args()

    if len(args.files) < 2:
        parser.error("Give at least two rating files.")

    # ---- Load every reviewer's file ---------------------------------------
    print("Reading rating files")
    reviewers = {}
    for file_name in args.files:
        path = Path(file_name)
        name = reviewer_name(path)
        if name in reviewers:
            parser.error(f"Two files give the reviewer name {name}.")
        reviewers[name] = load_ratings(path, args.sheet).set_index("pair_id")
        unknown = reviewers[name].query("rating == '' and rating_raw != ''")["rating_raw"].unique().tolist()
        if unknown:
            print(f"  warning: {path.name} has unrecognized ratings {unknown}; treated as blank.")
    names = list(reviewers)

    adjusted = {}
    if args.rate_off_category_weak:
        for name, table in reviewers.items():
            rows = (table["flag"] == "off-category") & (table["rating"] == "")
            adjusted[name] = table.index[rows].tolist()
            table.loc[rows, "rating"] = "weak"
            table.loc[rows, "note"] = table.loc[rows, "note"].map(
                lambda note: (note + " " if note else "") + ADJUSTED_MARK)
            if adjusted[name]:
                print(f"  {name}: counted as weak (flagged off-category, not rated): "
                      f"{', '.join(adjusted[name])}")

    pair_ids = sorted(set().union(*[table.index for table in reviewers.values()]))
    for name, table in reviewers.items():
        missing = [pair for pair in pair_ids if pair not in table.index]
        if missing:
            print(f"  warning: {name} has no row for {', '.join(missing)}")

    def cell(name: str, pair: str, column: str) -> str:
        table = reviewers[name]
        return table.at[pair, column] if pair in table.index else ""

    # ---- One comparison row per pair --------------------------------------
    rows = []
    for pair in pair_ids:
        ratings = [cell(name, pair, "rating") for name in names]
        flags = [cell(name, pair, "flag") for name in names]
        status, agreed = classify(ratings)
        row = {"pair_id": pair}
        row.update({f"rating_{name}": rating for name, rating in zip(names, ratings)})
        row["status"] = status
        row["agreed_rating"] = agreed      # blank when unresolved: settle at the conference
        row.update({f"flag_{name}": flag for name, flag in zip(names, flags)})
        row.update({f"note_{name}": cell(name, pair, "note") for name in names})
        rows.append(row)
    comparison = pd.DataFrame(rows)

    if args.pairs:
        wanted = ["pair_id", "match_type", "gold", "resume_category", "posting_category", "job_title",
                  "resume", "job_posting"]
        pairs = pd.read_csv(args.pairs, dtype=str, keep_default_na=False)
        pairs = pairs[[column for column in wanted if column in pairs.columns]]
        comparison = pairs.merge(comparison, on="pair_id", how="right")

    reviews = {}
    for item in args.review:
        pair, _, reason = item.partition("=")
        pair = pair.strip().upper()
        if pair not in set(comparison["pair_id"]):
            parser.error(f"--review names {pair}, which is not in the rating files.")
        reviews[pair] = reason.strip() or "Marked for further review"
    comparison["further_review"] = comparison["pair_id"].map(reviews).fillna("")

    # ---- Report -----------------------------------------------------------
    print(f"\n{len(pair_ids)} pairs, {len(names)} reviewers: {', '.join(names)}")

    print("\n1. Ratings given by each reviewer")
    summary = pd.DataFrame({
        name: {
            **{label: int((comparison[f"rating_{name}"] == label).sum()) for label in RATINGS},
            "not rated": int((comparison[f"rating_{name}"] == "").sum()),
            "flagged": int((comparison[f"flag_{name}"] != "").sum()),
        }
        for name in names
    }).T
    print(summary.to_string())

    print("\n2. Agreement between each two reviewers (pairs both rated)")
    for first, second in combinations(names, 2):
        both = comparison[(comparison[f"rating_{first}"] != "") & (comparison[f"rating_{second}"] != "")]
        a, b = both[f"rating_{first}"].tolist(), both[f"rating_{second}"].tolist()
        same = sum(x == y for x, y in zip(a, b))
        opposite = sum({x, y} == {"strong", "weak"} for x, y in zip(a, b))
        share = f"{same / len(a):.0%}" if a else "n/a"
        print(f"  {first} and {second}: {same} of {len(a)} agree ({share}), "
              f"Cohen's kappa {describe_kappa(cohen_kappa(a, b))}, strong-versus-weak clashes: {opposite}")

    rating_columns = [f"rating_{name}" for name in names]
    complete = comparison[(comparison[rating_columns] != "").all(axis=1)]
    print(f"\n3. Agreement among all {len(names)} reviewers")
    print(f"  Pairs rated by everyone: {len(complete)} of {len(comparison)}")
    if len(complete):
        unanimous = int(complete[rating_columns].nunique(axis=1).eq(1).sum())
        print(f"  Unanimous: {unanimous} of {len(complete)} ({unanimous / len(complete):.0%})")
        if len(names) > 2:
            print(f"  Fleiss' kappa: {describe_kappa(fleiss_kappa(complete[rating_columns].values.tolist()))}")

    print("\n4. Status of each pair")
    print(comparison["status"].value_counts().to_string())
    flag_columns = [f"flag_{name}" for name in names]
    flagged = comparison[(comparison[flag_columns] != "").any(axis=1)]
    print(f"Pairs with a data flag from at least one reviewer: {len(flagged)} "
          f"({', '.join(flagged['pair_id'])})")

    def show(row) -> None:
        title = f"  {row['job_title'][:60]}" if "job_title" in row else ""
        tags = f" [{row['match_type']}]" if "match_type" in row and row["match_type"] else ""
        tags += " [gold]" if "gold" in row and str(row["gold"]).lower() == "true" else ""
        agreed = f"  agreed: {row['agreed_rating']}" if row["agreed_rating"] else ""
        print(f"\n{row['pair_id']}{tags}  {row['status']}{agreed}{title}")
        for name in names:
            rating = row[f"rating_{name}"] or "(not rated)"
            flag = f" flag: {row[f'flag_{name}']}" if row[f"flag_{name}"] else ""
            note = row[f"note_{name}"]
            note = note if len(note) <= 150 else note[:147] + "..."
            print(f"    {name:<4} {rating:<12}{flag}  {note}")

    unresolved = comparison[(comparison["agreed_rating"] == "") | (comparison["further_review"] != "")]
    print(f"\n5. Pairs needing attention (no majority rating, or marked for review): {len(unresolved)}")
    for _, row in unresolved.iterrows():
        show(row)
        if row["further_review"]:
            print(f"    Further review: {row['further_review']}")

    if args.details:
        majority_rows = comparison[comparison["status"].str.startswith("majority")]
        print(f"\n6. Pairs settled by majority: {len(majority_rows)}")
        for _, row in majority_rows.iterrows():
            show(row)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".xlsx":
        write_workbook(comparison, names, out_path)
    else:
        # The full texts are left out of the CSV to keep it readable.
        comparison.drop(columns=["resume", "job_posting"], errors="ignore").to_csv(out_path, index=False)
    print(f"\nSaved the comparison to {out_path}. Unanimous and majority ratings are kept in "
          "'agreed_rating'; fill in the blank ones at the conference.")


if __name__ == "__main__":
    main()
