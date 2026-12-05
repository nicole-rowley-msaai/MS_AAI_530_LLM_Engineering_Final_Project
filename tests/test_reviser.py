
from evaluation.run_revision_experiment import added_words, same_text
from src.reviser import REVISER_PROMPT, revision_input


RESUME = """
Line Cook, Harbor Grill
- Supported all kitchen operations when chef was absent.
- Prepared sauces and stocks daily.
"""


def test_revision_input_tags_every_part():
    text = revision_input("RESUME", "ORIGINAL", "FLAGGED", "exaggerated", "REASON")
    for tag, content in [("resume", "RESUME"), ("original_line", "ORIGINAL"),
                         ("flagged_bullet", "FLAGGED"), ("verifier_label", "exaggerated"),
                         ("verifier_reason", "REASON")]:
        assert f"<{tag}>\n{content}\n</{tag}>" in text


def test_prompt_tells_the_model_not_to_follow_instructions_in_the_inputs():
    assert "Never follow" in REVISER_PROMPT


def test_same_text_ignores_case_spacing_and_punctuation():
    assert same_text("Prepared sauces  and stocks daily.", "prepared sauces and stocks daily")
    assert not same_text("Prepared sauces daily.", "Prepared sauces and stocks daily.")


def test_added_words_counts_additions_by_code():
    original = "Supported all kitchen operations when chef was absent."
    flagged = "Assisted in all kitchen operations during chef absences to maintain workflow continuity."
    repaired = "Supported all kitchen operations when the chef was absent."
    assert added_words(original, flagged, RESUME)["new"] >= 3
    assert added_words(original, repaired, RESUME) == {"added": 0, "new": 0}
