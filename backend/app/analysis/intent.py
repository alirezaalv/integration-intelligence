"""Rule-based intent and domain classification."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.lexicon import config, phrase_in

SUPPORTED_INTENTS = {"new_integration"}
INTENT_LABELS = {
    "new_integration": "New third-party vendor integration",
    "vendor_replacement": "Vendor replacement",
    "api_version_migration": "API version migration",
    "feature_extension": "Feature extension",
    "vendor_comparison": "Vendor comparison",
    "integration_troubleshooting": "Integration troubleshooting",
    "ambiguous": "Ambiguous request",
}


def classify_intent(prompt: str, has_vendor_docs: bool) -> dict[str, Any]:
    text = prompt.lower()
    scores: dict[str, int] = {}
    matched: dict[str, list[str]] = {}
    for intent, spec in config()["intents"].items():
        for pat in spec["patterns"]:
            if re.search(pat, text):
                scores[intent] = scores.get(intent, 0) + 1
                matched.setdefault(intent, []).append(pat)
    word_count = len(re.findall(r"\w+", prompt))
    if not scores:
        intent = "new_integration" if has_vendor_docs and word_count >= 8 else "ambiguous"
        reason = ("No explicit intent phrase; vendor documents are attached, so treated as a new integration request."
                  if intent == "new_integration" else "The request does not say what should be integrated or why.")
        return {"intent": intent, "confidence_basis": "fallback rule", "matched": {}, "explanation": reason, "supported": intent in SUPPORTED_INTENTS}
    # Specific intents beat the generic "integration" wording.
    specific = {k: v for k, v in scores.items() if k != "new_integration"}
    intent = max(specific, key=specific.get) if specific else "new_integration"
    if word_count < 6:
        return {"intent": "ambiguous", "confidence_basis": "too short", "matched": matched,
                "explanation": "The request is too short to extract requirements.", "supported": False}
    explanation = f"Matched {', '.join(matched[intent][:3])} → {INTENT_LABELS[intent]}."
    return {"intent": intent, "confidence_basis": "pattern rules", "matched": matched, "explanation": explanation,
            "supported": intent in SUPPORTED_INTENTS}


def detect_domain(texts: list[str]) -> dict[str, Any]:
    joined = " ".join(texts).lower()
    scores = {}
    for name, spec in config()["domains"].items():
        scores[name] = sum(1 for k in spec["keywords"] if phrase_in(k, joined))
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return {"domain": None, "scores": scores}
    return {"domain": best, "scores": scores, "label": config()["domains"][best].get("label", best)}
