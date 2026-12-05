
import html
import re
from difflib import SequenceMatcher


# Common words that carry no claim of their own. They are never marked,
# so the reader's eye goes to the words that matter.
STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "by",
    "for", "with", "from", "as", "is", "was", "were", "are", "be", "been",
    "that", "which", "this", "these", "those", "it", "its", "their", "all",
    "into", "through", "during", "while", "including", "per", "via",
}


# Reduce a word to a comparable form: lowercase, no surrounding punctuation.
def _key(word: str) -> str:
    return re.sub(r"^[^\w]+|[^\w]+$", "", word.lower())


# Strip a common ending so that simple changes of tense, number or word form
# count as the same word: "manage", "managed" and "managing", or "supervised"
# and "supervision". Deliberately light, so that real additions stay marked.
SUFFIXES = ("ations", "ation", "ions", "ion", "ings", "ing", "ed", "es", "ly", "s")


def _stem(word: str) -> str:
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


# True when every part of the word (parts are split at hyphens, so that
# "high-volume" matches "high volume") is found among the given stems.
def _in_stems(word: str, stems: set[str]) -> bool:
    parts = [part for part in word.split("-") if part]
    return bool(parts) and all(
        part in STOP_WORDS or _stem(part) in stems for part in parts
    )


def _stems(text: str) -> set[str]:
    stems = set()
    for word in text.split():
        for part in _key(word).split("-"):
            if part:
                stems.add(_stem(part))
    return stems


# Label every word of the suggested bullet as one of:
#   "same"   - also in the original line (or a common word)
#   "moved"  - not in the original line, but found elsewhere in the resume
#   "new"    - found nowhere in the resume
# Returns a list of (word, label) in the order of the suggested bullet.
def classify_words(
    original: str,
    suggested: str,
    resume: str = "",
) -> list[tuple[str, str]]:
    original_keys = [_key(word) for word in original.split()]
    suggested_words = suggested.split()
    suggested_keys = [_key(word) for word in suggested_words]

    original_stems = _stems(original)
    resume_stems = _stems(resume)

    # Words that line up with the original, allowing for reordering.
    aligned = [False] * len(suggested_words)
    matcher = SequenceMatcher(a=original_keys, b=suggested_keys, autojunk=False)
    for block in matcher.get_matching_blocks():
        for position in range(block.b, block.b + block.size):
            aligned[position] = True

    labels = []
    for word, key, is_aligned in zip(suggested_words, suggested_keys, aligned):
        if not key or key in STOP_WORDS or is_aligned:
            labels.append((word, "same"))
        elif _in_stems(key, original_stems):
            labels.append((word, "same"))
        elif resume_stems and _in_stems(key, resume_stems):
            labels.append((word, "moved"))
        else:
            labels.append((word, "new"))

    return labels


# Count the marked words, for a one-line summary beside the bullet.
def count_changes(labels: list[tuple[str, str]]) -> dict[str, int]:
    return {
        "moved": sum(label == "moved" for _, label in labels),
        "new": sum(label == "new" for _, label in labels),
    }


# Build safe HTML that shows the suggested bullet with its added words
# marked. Words new to the resume are bold and underlined as well as
# shaded, so the two kinds of mark differ by more than color.
def highlight_html(labels: list[tuple[str, str]]) -> str:
    parts = []

    for word, label in labels:
        safe = html.escape(word)

        if label == "new":
            parts.append(
                '<mark style="background:#ffd6a5;color:#000;padding:0 2px;'
                'border-radius:3px;"><strong><u>' + safe + "</u></strong></mark>"
            )
        elif label == "moved":
            parts.append(
                '<mark style="background:#fff3b0;color:#000;padding:0 2px;'
                'border-radius:3px;">' + safe + "</mark>"
            )
        else:
            parts.append(safe)

    return " ".join(parts)
