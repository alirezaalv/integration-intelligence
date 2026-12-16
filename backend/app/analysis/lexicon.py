"""Access to the rule configuration in concepts.yaml and small text helpers."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).with_name("concepts.yaml")


@lru_cache
def config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def singular(word: str) -> str:
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("sses"):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def words(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9\-]*", text.lower())


def phrase_in(phrase: str, text: str) -> bool:
    phrase = phrase.lower()
    if phrase.endswith(" ") or phrase.startswith(" "):
        return phrase in f" {text.lower()} "
    return re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", text.lower()) is not None


def detect_actions(text: str) -> list[str]:
    found = []
    for name, spec in config()["actions"].items():
        if any(phrase_in(p, text) for p in spec.get("phrases", [])):
            found.append(name)
    # Refinements: "receive ... notifications" is an inbound event requirement, not a customer notification.
    lowered = text.lower()
    inbound = re.search(r"receive[a-z ]*(notifications?|updates?|events?|webhooks?)\b.*\bfrom\b", lowered) or "webhook" in lowered
    if "notify" in found and inbound and not re.search(r"\bnotify\b", lowered):
        found.remove("notify")
        if "receive_events" not in found:
            found.append("receive_events")
    if "receive_events" in found and not inbound and re.search(r"notifications?", lowered):
        found.remove("receive_events")
        if "notify" not in found:
            found.append("notify")
    if "receive_events" in found and "notify" in found:
        found.remove("receive_events")
    if "receive_events" in found and "update" in found:
        found.remove("update")
    if "read" in found and "changes" in found:
        found.remove("read")
    if "cancel" in found and "create" in found and not re.search(r"\b(initiate|create|submit)\b", lowered):
        found.remove("create")
    if "dedupe" in found:
        for generic in ("create", "update", "read"):
            if generic in found and not re.search(rf"\b{generic}\b", lowered):
                found.remove(generic)
    if "sync" in found and "notify" in found and "notification" not in lowered:
        found.remove("notify")
    if "tenant_config" in found:
        found = [a for a in found if a in {"tenant_config"}]
    if "multi_institution" in found:
        found = [a for a in found if a == "multi_institution"]
    return found


def domain_nouns(domain: str | None) -> list[str]:
    if not domain:
        return []
    return list(config()["domains"].get(domain, {}).get("nouns", []))


_MODIFIERS = {"a", "an", "the", "their", "its", "our", "new", "existing", "pending", "all", "any", "each", "every", "multiple", "customer's",
              "customers'", "own", "same", "single", "individual", "bulk", "outgoing", "incoming", "of", "to", "from", "for", "and"}
_NON_OBJECTS = {"whether", "made", "if", "how", "what", "status", "able", "sure", "it", "them", "that", "this", "with", "when", "within", "in", "on", "data", "information"}


def verb_objects(text: str) -> list[str]:
    """Head nouns that directly follow an action phrase: 'create shipments' -> ['shipment']."""
    ws = words(text)
    out: list[str] = []
    phrases = {p for spec in config()["actions"].values() for p in spec.get("phrases", []) if " " not in p}
    for i, w in enumerate(ws):
        if w not in phrases:
            continue
        for nxt in ws[i + 1:i + 4]:
            if nxt in _MODIFIERS:
                continue
            if nxt not in _NON_OBJECTS and nxt not in phrases and len(nxt) > 2:
                out.append(singular(nxt))
            break
    return list(dict.fromkeys(out))


def detect_objects(text: str, domain: str | None) -> list[str]:
    nouns = set()
    ws = [singular(w) for w in words(text)]
    pools = [config()["domains"][domain]] if domain in config()["domains"] else list(config()["domains"].values())
    for d in pools:
        for n in d.get("nouns", []):
            if n in ws:
                nouns.add(n)
    if not nouns:  # unknown domain vocabulary: fall back to the noun the action applies to
        nouns.update(verb_objects(text))
    return sorted(nouns) or domain_nouns(domain)[:1]


def known_domain_nouns() -> set[str]:
    out: set[str] = set()
    for d in config()["domains"].values():
        out.update(d.get("nouns", []))
    for k, v in config().get("noun_aliases", {}).items():
        out.add(k)
        out.update(v)
    return out


def expand_nouns(nouns: list[str]) -> set[str]:
    aliases = config().get("noun_aliases", {})
    out = set(nouns)
    for n in nouns:
        out.update(aliases.get(n, []))
    return out


def path_resource(path: str) -> str | None:
    segs = [s for s in path.strip("/").split("/") if s and not s.startswith("{")]
    return singular(segs[0]) if segs else None


def is_item_path(path: str) -> bool:
    return path.rstrip("/").endswith("}")
