
"""Builds an updated resume as a Word document (.docx).

The bullets the user chose to keep replace their original lines. Nothing
here calls an AI model: lines are found and replaced by code.

Two paths:
- The resume was uploaded as a Word file: the file is edited in place, so
  fonts, spacing, bullet symbols, and layout are kept.
- The resume was a PDF or pasted text: the original layout is not
  available, so a plainly formatted Word file is built from the text.
"""

import re
import zipfile
from dataclasses import dataclass, field
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph
from docx.text.run import Run


# Largest Word file accepted, in bytes.
MAX_DOCX_BYTES = 5 * 1024 * 1024

# Reasons a kept bullet could not be placed, shown to the user.
NOT_FOUND = "its original line was not found word for word in your resume"
SPANS_PARAGRAPHS = "its original text runs across more than one paragraph"
OVERLAPS = "another kept bullet already replaced the same line"
EMPTY = "the bullet is empty"
HAS_OBJECT = "its original line contains an image or an automatic field"

# Typographic characters treated as their plain equivalents when matching.
_PLAIN = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ",
})

# Symbols that mark a bullet at the start of a line of plain text.
_BULLET_MARK = re.compile(r"^\s*[•●▪◦·∙*\-–]\s+")

# Punctuation not doubled when the new bullet already ends with it.
_END_MARKS = ".;,:"

# Elements that are lost if a run's text is rewritten.
_OBJECT_TAGS = [
    qn("w:drawing"), qn("w:pict"), qn("w:object"),
    qn("w:fldChar"), qn("w:instrText"),
]
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


# One kept bullet: the line it replaces and the text to put there.
@dataclass
class Replacement:
    original_text: str
    new_text: str


# The finished file, with which bullets were placed and which were not.
@dataclass
class ExportResult:
    data: bytes
    applied: list[int] = field(default_factory=list)
    skipped: list[tuple[int, str]] = field(default_factory=list)


# Lowercase text and collapse whitespace, remembering where each kept
# character came from so a match can be traced back to the original text.
def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    characters, positions = [], []
    after_space = True

    for position, character in enumerate(text.translate(_PLAIN)):
        if character.isspace():
            if not after_space:
                characters.append(" ")
                positions.append(position)
                after_space = True
        else:
            lowered = character.lower()
            characters.append(lowered if len(lowered) == 1 else character)
            positions.append(position)
            after_space = False

    if characters and characters[-1] == " ":
        characters.pop()
        positions.pop()

    return "".join(characters), positions


# Find every place a quote appears in the text, ignoring case, line
# breaks, and extra spaces. Returns (start, end) positions in the text.
def find_spans(text: str, quote: str) -> list[tuple[int, int]]:
    normalized_text, positions = _normalize_with_map(text)
    normalized_quote, _ = _normalize_with_map(quote)

    # Try the quote as given, then without surrounding quote marks or
    # final punctuation, as the app's quote check does.
    candidates = [normalized_quote, normalized_quote.strip("\"'.… ")]

    for candidate in candidates:
        if not candidate:
            continue

        spans, start = [], normalized_text.find(candidate)

        while start != -1:
            last = start + len(candidate) - 1
            spans.append((positions[start], positions[last] + 1))
            start = normalized_text.find(candidate, start + 1)

        if spans:
            return spans

    return []


# Tidy the text of a kept bullet before it goes into the resume.
def _clean_bullet(text: str) -> str:
    text = " ".join(text.split())
    return _BULLET_MARK.sub("", text).strip()


# Decide where each kept bullet goes. Each unit is a piece of text that a
# bullet must sit inside: a paragraph of a Word file, or the whole of a
# plain-text resume.
def _plan(units: list[str], replacements: list[Replacement]):
    planned, skipped = [], []
    taken: dict[int, list[tuple[int, int]]] = {}

    for index, replacement in enumerate(replacements):
        new_text = _clean_bullet(replacement.new_text)

        if not new_text:
            skipped.append((index, EMPTY))
            continue

        placed, overlapped = False, False

        for unit_index, unit in enumerate(units):
            for start, end in find_spans(unit, replacement.original_text):

                # Do not double the final punctuation mark.
                if new_text[-1] in _END_MARKS and unit[end:end + 1] == new_text[-1]:
                    end += 1

                if any(start < other_end and other_start < end
                       for other_start, other_end in taken.get(unit_index, [])):
                    overlapped = True
                    continue

                taken.setdefault(unit_index, []).append((start, end))
                planned.append((unit_index, start, end, new_text, index))
                placed = True
                break

            if placed:
                break

        if not placed:
            skipped.append((index, OVERLAPS if overlapped else NOT_FOUND))

    return planned, skipped


# Open an uploaded Word file, with errors the user can act on.
def _open_docx(data: bytes):
    if len(data) > MAX_DOCX_BYTES:
        raise ValueError("Word file exceeds the 5 MB limit.")

    try:
        return Document(BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise ValueError(
            "This file could not be read as a Word document (.docx)."
        ) from error


# List every paragraph in reading order, including those inside tables
# and text boxes. Skips the duplicate copy Word keeps for older versions.
def _paragraphs(document) -> list[Paragraph]:
    paragraphs = []

    for element in document.element.body.iter(qn("w:p")):
        if any(parent.tag == _FALLBACK for parent in element.iterancestors()):
            continue
        paragraphs.append(Paragraph(element, document))

    return paragraphs


# List the runs of text that belong to this paragraph itself, including
# text inside links, but not text in a text box anchored to it.
def _runs(paragraph: Paragraph) -> list[Run]:
    runs = []

    for element in paragraph._p.iter(qn("w:r")):
        owner = next(
            parent for parent in element.iterancestors()
            if parent.tag == qn("w:p")
        )
        if owner is paragraph._p:
            runs.append(Run(element, paragraph))

    return runs


def _paragraph_text(paragraph: Paragraph) -> str:
    return "".join(run.text for run in _runs(paragraph))


# Extract readable text from an uploaded Word file.
def extract_docx_text(uploaded_file) -> str:
    document = _open_docx(uploaded_file.getvalue())

    text = "\n".join(
        line for line in
        (_paragraph_text(paragraph).strip() for paragraph in _paragraphs(document))
        if line
    )

    if not text:
        raise ValueError("No readable text found in this Word file.")

    return text


# Replace part of a paragraph's text while keeping its formatting. The new
# text goes into the first run the old text touched, so it takes that
# run's font, size, and emphasis. Runs outside the old text are untouched.
def _replace_in_paragraph(
    paragraph: Paragraph, start: int, end: int, new_text: str
) -> bool:
    offset, touched = 0, []

    for run in _runs(paragraph):
        length = len(run.text)
        if length and offset < end and start < offset + length:
            touched.append((run, offset))
        offset += length

    if not touched:
        return False

    # Rewriting a run would drop a picture or field stored inside it.
    for run, _ in touched:
        if any(run._r.find(".//" + tag) is not None for tag in _OBJECT_TAGS):
            return False

    for position, (run, run_start) in enumerate(touched):
        text = run.text
        cut_from = max(start, run_start) - run_start
        cut_to = min(end, run_start + len(text)) - run_start
        insert = new_text if position == 0 else ""
        run.text = text[:cut_from] + insert + text[cut_to:]

    return True


def _save(document) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# Edit an uploaded Word resume in place, keeping its formatting.
def update_docx_resume(
    data: bytes, replacements: list[Replacement]
) -> ExportResult:
    document = _open_docx(data)
    paragraphs = _paragraphs(document)
    units = [_paragraph_text(paragraph) for paragraph in paragraphs]

    planned, skipped = _plan(units, replacements)

    # A line the code could not find inside one paragraph may still be
    # present across two, for example when two bullets were merged.
    whole_text = "\n".join(units)
    skipped = [
        (index, SPANS_PARAGRAPHS)
        if reason == NOT_FOUND
        and find_spans(whole_text, replacements[index].original_text)
        else (index, reason)
        for index, reason in skipped
    ]

    applied = []

    # Work from the end of each paragraph so earlier positions stay valid.
    for unit_index, start, end, new_text, index in sorted(
        planned, key=lambda item: (item[0], -item[1])
    ):
        if _replace_in_paragraph(paragraphs[unit_index], start, end, new_text):
            applied.append(index)
        else:
            skipped.append((index, HAS_OBJECT))

    return ExportResult(_save(document), sorted(applied), sorted(skipped))


# Build a plainly formatted Word resume from PDF or pasted text.
def build_docx_resume(
    resume_text: str, replacements: list[Replacement]
) -> ExportResult:
    planned, skipped = _plan([resume_text], replacements)

    # Replace from the end of the text so earlier positions stay valid.
    text = resume_text
    for _, start, end, new_text, _ in sorted(
        planned, key=lambda item: -item[1]
    ):
        text = text[:start] + new_text + text[end:]

    document = Document()
    document.core_properties.author = ""
    document.core_properties.title = "Resume"

    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(4)

    for line in text.splitlines():
        line = " ".join(line.translate({0x00A0: " "}).split())

        if _BULLET_MARK.match(line):
            document.add_paragraph(
                _BULLET_MARK.sub("", line), style="List Bullet"
            )
        else:
            # Blank lines become empty paragraphs to keep sections apart.
            document.add_paragraph(line)

    applied = sorted(index for _, _, _, _, index in planned)
    return ExportResult(_save(document), applied, sorted(skipped))


# Build the updated resume from whichever form the user provided.
def export_resume(
    resume_text: str,
    replacements: list[Replacement],
    original_docx: bytes | None = None,
) -> ExportResult:
    if original_docx is not None:
        return update_docx_resume(original_docx, replacements)

    return build_docx_resume(resume_text, replacements)
