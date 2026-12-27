"""The proof receipt: every sentence of a reply must name where it came from. No AI involved.

Claude writes the receipt with the draft. This script checks it:
  1. every sentence is a greeting or sign-off, or has proof;
  2. each proof exists for this ticket (a record, the message, the right approved answer, a standard line);
  3. every number, amount and date in the sentence appears in the proof it names.
It cannot tell whether the words mean what the proof says. A person reads them side by side.
"""
import re

from answers import expected, load
from grounding import amounts, dates, numbers

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split(text):
    return [part for part in SENTENCE_SPLIT.split((text or "").strip()) if part]


def money(amount):
    return f"{amount:.2f} dollars"


def sources(item, book):
    """Everything this ticket's reply is allowed to point to, as {reference: text}."""
    facts = item.get("facts") or {}
    customer, order = facts.get("customer"), facts.get("order")
    found = {}
    if not customer:
        found["customer.none"] = f"no customer record matches {item.get('customer_id')}"
    elif customer.get("locked_since"):
        found["customer.locked_since"] = f"account locked since {customer['locked_since']}"
    if order:
        found["order.id"] = f"order {order['id']}"
        found["order.status"] = "order status: " + order["status"]
        if order.get("shipped_at"):
            found["order.shipped_at"] = f"shipped {order['shipped_at']}"
        if order.get("tracking_last_update"):
            found["order.tracking_status"] = "tracking: " + order["tracking_status"].replace("_", " ")
            found["order.tracking_last_update"] = f"tracking last updated {order['tracking_last_update']}"
    for n, charge in enumerate(facts.get("charges", []), 1):
        found[f"charge.{n}"] = (f"{charge['kind'].replace('_', ' ')} of {money(charge['amount'])} "
                                f"on {charge['charged_at']}, {charge['description']}")
    found["ticket"] = item.get("subject", "") + ". " + item.get("body", "")
    language = item.get("language", "EN")
    answer = expected(item, book)
    if answer:
        for n, sentence in enumerate(split(answer["text"]), 1):
            found[f"{answer['id']}.{n}"] = sentence
    else:
        found["HOLD"] = split(book["holding"][language])[1]
    for reference, text in book["standard"].items():
        found[reference] = text[language]
    return found


def rows(item, book=None):
    """One row per sentence of the draft: its proof, and what is wrong with it, if anything."""
    book = book or load()
    available = sources(item, book)
    claimed = {entry["sentence"]: entry["proof"] for entry in item.get("receipt") or []}
    out = []
    for sentence in split(item.get("draft")):
        row = {"sentence": sentence, "plain": sentence in book["plain"], "proof": [], "problem": None}
        refs = claimed.get(sentence, [])
        if not row["plain"]:
            unknown = [ref for ref in refs if ref not in available]
            row["proof"] = [{"ref": ref, "text": available[ref]} for ref in refs if ref in available]
            cited = " ".join(p["text"] for p in row["proof"])
            if not refs:
                row["problem"] = "no proof for: " + sentence
            elif unknown:
                row["problem"] = "proof not found for this ticket: " + ", ".join(unknown)
            elif numbers(sentence) - numbers(cited) or dates(sentence) - dates(cited) or amounts(sentence) - amounts(cited):
                row["problem"] = "number or date not in its proof: " + sentence
        out.append(row)
    return out


def problems(item, book=None):
    return [row["problem"] for row in rows(item, book) if row["problem"]]
