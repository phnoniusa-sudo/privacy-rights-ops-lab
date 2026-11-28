"""35.2: recognize a request from the person's own words."""

from __future__ import annotations

from .schema import CLASSIFIER_RULES


def classify(text: str) -> str | None:
    t = " ".join(text.lower().split())
    for rtype, cues in CLASSIFIER_RULES:
        if any(c in t for c in cues):
            return rtype
    return None
