"""Check that a draft only states facts the records or the ticket back up. No AI involved.
Rules:
1. Every number in the draft (amounts, days, order numbers) must appear in the records for that ticket or in the ticket text.
2. Every date ("November 1", "3 novembre") must be a date in the records, the approved answer or the ticket.
3. Every amount ("64.50 dollars") must be a charge, an order total, or an amount from the approved answer or the ticket.
4. Status claims (in transit, delivered, account locked, not shipped) must match the records.
5. The draft may not say an action was already taken ("we have cancelled your order").
6. For billing and delivery tickets with an order on record, the draft must name the order number.
"""
import json
import re

from answers import expected

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")

# (pattern, what the records must say)
CLAIMS = [
    (re.compile(r"\bin transit\b|\ben transit\b", re.I), "in transit", lambda f: bool(f["order"]) and f["order"]["tracking_status"] == "in_transit"),
    (re.compile(r"\b(?:was|were|been) delivered\b|\ba été livré", re.I), "delivered", lambda f: bool(f["order"]) and f["order"]["status"] == "delivered"),
    (re.compile(r"account (?:is|was|has been) locked|compte (?:est|a été) (?:bloqué|verrouillé)", re.I), "account locked", lambda f: bool(f["customer"]) and f["customer"]["account_status"] == "locked"),
    (re.compile(r"\b(?:has|have) not shipped\b|pas encore été expédié|pas encore expédié", re.I), "not shipped yet", lambda f: bool(f["order"]) and f["order"]["status"] == "processing"),
]


MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "janvier": 1, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "août": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
}
EN_DATE = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})(?:st|nd|rd|th)?\b", re.I)
FR_DATE = re.compile(r"\b(\d{1,2})(?:er)? (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)", re.I)
ISO_DATE = re.compile(r"\b\d{4}-(\d{2})-(\d{2})\b")
AMOUNT = re.compile(r"\$ ?(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?) ?(?:dollars?\b|\$)", re.I)
ACTION = re.compile(
    r"\b(?:we have|we've|has been|have been) (?:already )?(?:cancell?ed|refunded|processed|issued|unlocked|reset|replaced|reshipped|updated|changed|fixed|opened)\b"
    r"|(?:nous avons|a été|ont été) (?:déjà )?(?:annulé|remboursé|débloqué|réinitialisé|remplacé|mis à jour|modifié|corrigé|ouvert)",
    re.I,
)


def dates(text):
    """(month, day) pairs written in the text, in English, French or ISO form."""
    found = {(MONTHS[m.lower()], int(d)) for m, d in EN_DATE.findall(text)}
    found |= {(MONTHS[m.lower()], int(d)) for d, m in FR_DATE.findall(text)}
    found |= {(int(m), int(d)) for m, d in ISO_DATE.findall(text)}
    return found


def amounts(text):
    return {normalize(a or b) for a, b in AMOUNT.findall(text)}


def normalize(token):
    """Compare numbers by value: 54, 54.0 and 54,00 are the same number."""
    value = float(token.replace(",", "."))
    return str(int(value)) if value == int(value) else repr(value)


def fact_text(facts):
    """The facts a draft may rely on, as one string. Row ids of customers, charges and policies are left out."""
    keep = {
        "customer": {k: v for k, v in (facts.get("customer") or {}).items() if k != "id"},
        "order": facts.get("order"),
        "charges": [{k: v for k, v in c.items() if k != "id"} for c in facts.get("charges", [])],
    }
    return json.dumps(keep, ensure_ascii=False)


def answer_text(item):
    """The wording of the approved answer this ticket needs. Its rules and numbers may be quoted."""
    answer = expected(item)
    return answer["text"] if answer else ""


def numbers(text):
    return {normalize(t) for t in NUMBER.findall(text)}


def problems(item):
    facts = item.get("facts")
    draft = item.get("draft") or ""
    if not isinstance(facts, dict):
        return ["no lookup result to check the draft against"]
    found = []
    source = " ".join([fact_text(facts), answer_text(item), item.get("subject", ""), item.get("body", "")])
    allowed = numbers(source)
    unknown = sorted({normalize(t) for t in NUMBER.findall(draft)} - allowed)
    if unknown:
        found.append("number not in the records or the ticket: " + ", ".join(unknown))
    if dates(draft) - dates(source):
        wrong = ", ".join(sorted(f"{m:02d}-{d:02d}" for m, d in dates(draft) - dates(source)))
        found.append("date not in the records or the ticket (month-day): " + wrong)
    money = [c["amount"] for c in facts.get("charges", [])] + ([facts["order"]["total"]] if facts.get("order") else [])
    allowed_amounts = {normalize(str(a)) for a in money} | amounts(source)
    if amounts(draft) - allowed_amounts:
        found.append("amount not in the records or the ticket: " + ", ".join(sorted(amounts(draft) - allowed_amounts)))
    if ACTION.search(draft):
        found.append("says an action was already taken")
    for pattern, label, supported in CLAIMS:
        if pattern.search(draft) and not supported(facts):
            found.append(f"claims '{label}' but the records do not say so")
    order = facts.get("order")
    if order and item.get("category") in {"billing", "delivery"} and str(order["id"]) not in draft:
        found.append(f"draft does not name order {order['id']}")
    return found
