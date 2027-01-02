"""
Shared words: does a passage use the words of the question?

Similarity compares meaning, so a question about boiling an egg comes close to a note about
baking bread. The words tell them apart, because the two have none in common.
"""

import re
from typing import Set

_WORD = re.compile(r"[^\W_]+")

# Words that hold a sentence together
_COMMON = frozenset(
    "a about after all also am an and any are as at be because been before but by can could "
    "did do does doing for from had has have how i if in into is it its just like may me more "
    "most my no not of off on one only or other our out over should so some such than that "
    "the their them then there these they this those to too up was we were what when where "
    "which while who why will with would you your".split()
)

# Words that belong to asking, whatever the question is about
_ASKING = frozenset(
    "best better find get good happen happens know long make mean means much many need often "
    "time use want way".split()
)


def _stem(word: str) -> str:
    """Cut off common endings, so that "package" and "packages" count as the same word."""
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    for ending, shortest in (("ing", 4), ("ed", 4), ("es", 4), ("s", 3)):
        if word.endswith(ending) and len(word) - len(ending) >= shortest and word[-2:] != "ss":
            word = word[: -len(ending)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def topic_words(text: str) -> Set[str]:
    """The words that say what a text is about, without their endings."""
    words = _WORD.findall(text.lower())
    return {_stem(word) for word in words if word not in _COMMON and word not in _ASKING}


def share_a_word(question: str, passage: str) -> bool:
    """Whether the passage contains at least one topic word of the question."""
    return not topic_words(question).isdisjoint(topic_words(passage))
