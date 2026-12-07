
from io import BytesIO

import pytest
from docx import Document

from src.resume_export import (
    NOT_FOUND,
    OVERLAPS,
    SPANS_PARAGRAPHS,
    Replacement,
    build_docx_resume,
    export_resume,
    extract_docx_text,
    find_spans,
    update_docx_resume,
)


# Stands in for a Streamlit uploaded file.
class FakeUpload:
    def __init__(self, data: bytes):
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


def _to_bytes(document) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _lines(data: bytes) -> list[str]:
    return [p.text for p in Document(BytesIO(data)).paragraphs]


# A small formatted resume: a heading, a job line with a bold title, two
# bullets (one split into several runs, as Word often does), and a table.
def _sample_docx() -> bytes:
    document = Document()
    document.add_heading("Jordan Lee", level=1)

    job = document.add_paragraph()
    job.add_run("Office Assistant").bold = True
    job.add_run(", Brightside Dental, 2021 to 2024")

    document.add_paragraph("Managed incoming and outgoing calls.", style="List Bullet")

    split = document.add_paragraph(style="List Bullet")
    split.add_run("Scheduled ").italic = True
    split.add_run("patient appoint")
    split.add_run("ments each day")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skills"
    table.cell(0, 1).text = "Filed insurance claims weekly"

    return _to_bytes(document)


def test_find_spans_ignores_case_line_breaks_and_curly_quotes():
    text = "Led the  team’s\nweekly Review."
    assert find_spans(text, "led the team's weekly review") == [(0, len(text) - 1)]


def test_find_spans_returns_nothing_for_missing_text():
    assert find_spans("Managed calls.", "Managed budgets") == []


def test_docx_bullet_is_replaced_and_style_kept():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Managed incoming and outgoing calls.",
                    "Managed incoming and outgoing calls for a six-chair practice."),
    ])
    document = Document(BytesIO(result.data))
    paragraph = document.paragraphs[2]

    assert result.applied == [0] and result.skipped == []
    assert paragraph.text == "Managed incoming and outgoing calls for a six-chair practice."
    assert paragraph.style.name == "List Bullet"


def test_docx_text_outside_the_match_keeps_its_formatting():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Brightside Dental", "Brightside Dental Group"),
    ])
    job = Document(BytesIO(result.data)).paragraphs[1]

    assert job.text == "Office Assistant, Brightside Dental Group, 2021 to 2024"
    assert job.runs[0].text == "Office Assistant" and job.runs[0].bold


def test_docx_line_split_across_runs_is_replaced_once():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Scheduled patient appointments each day",
                    "Scheduled patient appointments daily"),
    ])
    paragraph = Document(BytesIO(result.data)).paragraphs[3]

    assert paragraph.text == "Scheduled patient appointments daily"
    assert paragraph.runs[0].italic


def test_docx_text_inside_a_table_is_replaced():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Filed insurance claims weekly", "Filed insurance claims every week"),
    ])
    table = Document(BytesIO(result.data)).tables[0]

    assert result.applied == [0]
    assert table.cell(0, 1).text == "Filed insurance claims every week"


def test_final_period_is_not_doubled():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Managed incoming and outgoing calls", "Handled all calls."),
    ])
    assert _lines(result.data)[2] == "Handled all calls."


def test_missing_line_is_skipped_and_reported():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Negotiated vendor contracts", "Negotiated contracts"),
    ])
    assert result.applied == []
    assert result.skipped == [(0, NOT_FOUND)]
    assert _lines(result.data) == _lines(_sample_docx())


def test_two_bullets_for_the_same_line_keep_the_first():
    original = "Managed incoming and outgoing calls."
    result = update_docx_resume(_sample_docx(), [
        Replacement(original, "First version."),
        Replacement(original, "Second version."),
    ])
    assert result.applied == [0]
    assert result.skipped == [(1, OVERLAPS)]
    assert _lines(result.data)[2] == "First version."


def test_text_across_two_paragraphs_is_reported():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Managed incoming and outgoing calls. Scheduled patient appointments each day",
                    "Merged bullet"),
    ])
    assert result.skipped == [(0, SPANS_PARAGRAPHS)]


def test_several_bullets_in_one_document():
    result = update_docx_resume(_sample_docx(), [
        Replacement("Scheduled patient appointments each day", "Scheduled appointments"),
        Replacement("Managed incoming and outgoing calls.", "Managed calls."),
    ])
    lines = _lines(result.data)

    assert result.applied == [0, 1]
    assert lines[2] == "Managed calls." and lines[3] == "Scheduled appointments"


def test_extract_docx_text_reads_paragraphs_and_tables():
    text = extract_docx_text(FakeUpload(_sample_docx()))

    assert "Office Assistant, Brightside Dental, 2021 to 2024" in text
    assert "Scheduled patient appointments each day" in text
    assert "Filed insurance claims weekly" in text


def test_file_that_is_not_a_word_document_is_rejected():
    with pytest.raises(ValueError, match="could not be read as a Word document"):
        extract_docx_text(FakeUpload(b"not a word file"))


def test_empty_word_document_is_rejected():
    with pytest.raises(ValueError, match="No readable text"):
        extract_docx_text(FakeUpload(_to_bytes(Document())))


def test_plain_text_resume_replaces_a_line_wrapped_by_a_pdf():
    resume = (
        "Jordan Lee\n"
        "• Managed incoming and outgoing\n"
        "calls for the front desk.\n"
        "• Ordered office supplies."
    )
    result = build_docx_resume(resume, [
        Replacement("Managed incoming and outgoing calls for the front desk.",
                    "Managed all front-desk calls."),
    ])
    document = Document(BytesIO(result.data))

    assert result.applied == [0]
    assert [p.text for p in document.paragraphs] == [
        "Jordan Lee", "Managed all front-desk calls.", "Ordered office supplies.",
    ]
    assert document.paragraphs[1].style.name == "List Bullet"


def test_plain_text_resume_reports_bullets_it_cannot_place():
    result = build_docx_resume("Managed calls.", [
        Replacement("Managed budgets.", "Managed large budgets."),
        Replacement("Managed calls.", "   "),
    ])
    assert result.applied == []
    assert [index for index, _ in result.skipped] == [0, 1]
    assert _lines(result.data) == ["Managed calls."]


def test_export_uses_the_word_file_when_one_was_uploaded():
    replacements = [Replacement("Managed incoming and outgoing calls.", "Managed calls.")]

    from_word = export_resume("ignored", replacements, _sample_docx())
    from_text = export_resume("Managed incoming and outgoing calls.", replacements)

    assert Document(BytesIO(from_word.data)).paragraphs[0].style.name == "Heading 1"
    assert _lines(from_text.data) == ["Managed calls."]
