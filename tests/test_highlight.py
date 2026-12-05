
from src.highlight import classify_words, count_changes, highlight_html


RESUME = """
Sales Associate, Campus Bookstore
- Helped build weekly sales reports in Excel for the store manager.
- Answered customer questions at the service desk.
- Trained 4 new staff on the register.
"""

ORIGINAL = "Helped build weekly sales reports in Excel for the store manager."


def labels_of(suggested, original=ORIGINAL, resume=RESUME):
    return dict(
        (word.strip(".,"), label)
        for word, label in classify_words(original, suggested, resume)
    )


def test_identical_text_has_no_marks():
    labels = classify_words(ORIGINAL, ORIGINAL, RESUME)
    assert all(label == "same" for _, label in labels)


def test_reordered_words_are_not_marked():
    labels = labels_of("Built weekly Excel sales reports for the store manager.")
    assert labels["Excel"] == "same"
    assert labels["reports"] == "same"


def test_tense_and_plural_changes_are_not_marked():
    labels = labels_of("Helping build a weekly sales report in Excel.")
    assert labels["Helping"] == "same"
    assert labels["report"] == "same"


def test_word_forms_and_hyphens_are_not_marked():
    original = "Carefully supervised children during high volume services."
    labels = labels_of("Careful supervision of children in high-volume service.", original=original)
    assert set(labels.values()) == {"same"}


def test_word_from_elsewhere_in_resume_is_marked_moved():
    labels = labels_of("Helped build weekly sales reports and trained staff.")
    assert labels["trained"] == "moved"
    assert labels["staff"] == "moved"


def test_word_absent_from_resume_is_marked_new():
    labels = labels_of("Built Tableau dashboards to inform regional strategy.")
    assert labels["Tableau"] == "new"
    assert labels["strategy"] == "new"


def test_common_words_are_never_marked():
    labels = classify_words(ORIGINAL, "Helped the manager to build reports with Excel.", RESUME)
    marked = [word for word, label in labels if label != "same"]
    assert marked == []


def test_without_resume_added_words_are_new():
    labels = dict(classify_words("Answered questions.", "Answered customer questions."))
    assert labels["customer"] == "new"


def test_count_changes():
    labels = classify_words(ORIGINAL, "Helped build Tableau reports and trained staff.", RESUME)
    assert count_changes(labels) == {"moved": 2, "new": 1}


def test_html_escapes_text_and_marks_new_words():
    labels = classify_words("Ran <b>reports</b>.", "Ran <b>reports</b> & <script>alert(1)</script> dashboards.", "")
    html = highlight_html(labels)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<mark" in html and "<u>" in html
