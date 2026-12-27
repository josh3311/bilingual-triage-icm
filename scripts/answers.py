"""The company's approved answers: read answers/mapping.md and the answer files. No AI involved.

The mapping and the answers are plain markdown so a person can read and edit them.
`pick_topic` works out, from fixed word rules, which answer a ticket needs. The reply check
compares that with the answer the draft says it used.
"""
import re

from common import ROOT

ANSWERS = ROOT / "answers"
NONE = "NONE"
ENTRY = re.compile(r"^## ([A-Z]{3}-\d{2}) (.+)$", re.M)


def read(name):
    return (ANSWERS / name).read_text(encoding="utf-8")


def labelled(block, label):
    """The text after a bold label such as **Answer (EN):** on its own line."""
    found = re.search(r"^\*\*" + re.escape(label) + r":\*\* (.+)$", block, re.M)
    return found.group(1).strip() if found else None


def load():
    """Read the mapping table, the answers it points to, the holding note and the receipt's fixed lines."""
    mapping_text = read("mapping.md")
    mapping = {}
    for line in mapping_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"[A-Z]{3}-\d{2}|NONE", cells[3]):
            mapping[cells[1]] = {"answer": cells[3], "file": cells[2]}
    entries = {}
    for name in sorted({m["file"] for m in mapping.values() if m["answer"] != NONE}):
        parts = ENTRY.split(read(name))
        for i in range(1, len(parts), 3):
            answer_id, title, block = parts[i], parts[i + 1].strip(), parts[i + 2]
            entries[answer_id] = {"title": title, "file": name,
                                  "EN": labelled(block, "Answer (EN)"), "FR": labelled(block, "Answer (FR)")}
    holding = {lang: labelled(mapping_text, f"Reply ({lang})") for lang in ("EN", "FR")}
    standard = {ref: {lang: labelled(mapping_text, f"{ref} ({lang})") for lang in ("EN", "FR")}
                for ref in ("STD-NEXT", "STD-MORE")}
    plain = [line[2:].strip() for line in mapping_text.partition("### Lines that need no proof")[2].splitlines()
             if line.startswith("- ")]
    return {"mapping": mapping, "entries": entries, "holding": holding, "standard": standard, "plain": plain}


def pick_topic(item, customer, order, charges):
    text = (item["subject"] + " " + item["body"]).lower()
    if re.search(r"sunday|dimanche", text):
        return "sunday_delivery"
    if re.search(r"opening hours|heures d.ouverture", text):
        return "holiday_hours"
    if re.search(r"\breturn|retour", text):
        return "return_policy"
    if re.search(r"receipt|(?:\bun|\ble|\bmon|\bdu) reçu\b", text):
        return "receipt"
    if re.search(r"adresse courriel|email address", text):
        return "email_change"
    if re.search(r"damaged|abîm|cracked|broken", text):
        return "product_defect"
    category = item.get("category")
    if category == "billing":
        payments = [c for c in charges if c["kind"] == "payment"]
        amounts = [c["amount"] for c in payments]
        return "double_charge" if len(amounts) != len(set(amounts)) else "billing_line"
    if category == "delivery":
        return "address_change" if order and order["status"] == "processing" else "late_delivery"
    if category == "account_access":
        return "locked_account" if customer and customer["account_status"] == "locked" else "password_reset"
    if category == "product_issue":
        return "app_issue" if re.search(r"\bapp\b|application", text) else "product_defect"
    if category == "complaint":
        return "complaint"
    return "general"


def expected(item, book=None):
    """The approved answer this ticket needs, or None when no answer covers it."""
    book = book or load()
    facts = item.get("facts") or {}
    topic = pick_topic(item, facts.get("customer"), facts.get("order"), facts.get("charges", []))
    answer_id = book["mapping"].get(topic, {}).get("answer", NONE)
    if answer_id == NONE:
        return None
    entry = book["entries"][answer_id]
    return {"id": answer_id, "title": entry["title"], "file": entry["file"], "text": entry[item.get("language", "EN")]}


def problems(item, book=None):
    """Does the draft name the right approved answer?"""
    book = book or load()
    used = item.get("answer_used")
    if not used:
        return ["no approved answer named"]
    wanted = expected(item, book)
    wanted_id = wanted["id"] if wanted else NONE
    if used != wanted_id:
        if used != NONE and used not in book["entries"]:
            return [f"names an approved answer that does not exist: {used}"]
        return [f"wrong approved answer: {used}, this ticket needs {wanted_id}"]
    found = []
    if not wanted:
        if (item.get("draft") or "").strip() != book["holding"].get(item.get("language")):
            found.append("no approved answer covers this, so the reply must be the holding note")
        if not item.get("needs_human"):
            found.append("no approved answer covers this, so it must go to a person")
    return found
