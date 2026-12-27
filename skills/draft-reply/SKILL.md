---
name: draft-reply
description: Use in stage 05_reply to write one short, polite DRAFT reply, built from the company's approved answer and the looked up records, to a support ticket in the ticket's own language (English or French). Never sends. Never promises.
---

# draft-reply

## What this skill does
It writes one draft reply for one ticket. A person approves it later. The draft is never sent by this skill.

## Input
One looked up ticket: `id`, `subject`, `body`, `language`, `category`, `priority`, `team`, `needs_human`, and `facts` with `customer`, `order`, `charges` and `lookup_status`. The approved answers are in `answers/`.

## Output (exactly this JSON, nothing else)
```json
{"id": "T014", "language": "EN", "answer_used": "DEL-01", "draft": "Hello, thank you for contacting us. ...", "receipt": [{"sentence": "...", "proof": ["order.id", "DEL-01.1"]}], "status": "waiting_for_approval"}
```

## Read before writing
1. Open `answers/mapping.md`. It says where each kind of answer lives.
2. Find the one row that matches what the customer is asking.
3. Open only that file, and read only that answer.
4. Put its id in `answer_used`, for example `BIL-01`.
5. If no row matches, or you can't tell, set `answer_used` to `NONE`, set `needs_human` to `true` and copy the holding note from `mapping.md` word for word. Do not write anything else.

Never write an answer from your own knowledge, and never borrow a nearby answer.

## Step by step
1. Look at `language`. Write the whole draft in that language. `EN` means English. `FR` means French.
2. Write 3 to 5 sentences in this order:
   1. Greeting.
   2. Show you understood the problem, or state what the records show, in one or two sentences.
   3. Say what happens next, in plain terms ("our team will review your request").
   4. Closing.
3. In French, use "vous" (formal). Greet with "Bonjour". Close with "Cordialement,".
4. In English, greet with "Hello". Close with "Kind regards,".
5. Sign English drafts "Customer Care Team". Sign French drafts "L'équipe du service à la clientèle".
6. Set `status` to `waiting_for_approval`.

## Use the facts
- Take every number, date, amount and status about this customer from `facts` or from the ticket. Copy them exactly.
- Take the company's rules from the approved answer. Say them in your own clear, simple words.
- On a billing or delivery ticket with an order on record, name the order number.
- Use short sentences and everyday words. Do not add rules that are not in the approved answer.
- Say "in transit", "delivered", "locked" or "not shipped yet" only when the records say so.
- If `lookup_status` is `not_found`, say you could not match the message to a customer record and that a team member will confirm details.
- If the records do not answer the question, say a team member will check. Do not fill the gap.

## Write the receipt
For every sentence except the greeting and sign-off, add one entry to `receipt`: the exact sentence and where it came from.

| Proof | Write it as |
|---|---|
| A customer record | `order.id`, `order.status`, `order.shipped_at`, `order.tracking_status`, `order.tracking_last_update`, `charge.1`, `charge.2`, `customer.locked_since`, `customer.none` |
| The customer's own message | `ticket` |
| A sentence of the approved answer | `DEL-01.2` (answer id, then sentence number) |
| A standard line in `mapping.md` | `STD-NEXT`, `STD-MORE` |
| The holding note | `HOLD` |

Name only proof that really says it. If you cannot name any, delete the sentence.

## Rules
- MUST write the whole draft in the ticket's language. MUST NOT mix languages.
- MUST NOT promise a refund, a replacement, compensation, a date, or a time limit.
- MUST NOT use these phrases (the script checks them, master list in `data/categories.json`):
  - English: "refund", "guarantee", "within 24 hours", "within 48 hours", "by tomorrow", "we promise", "compensation"
  - French: "remboursement garanti", "nous garantissons", "dans les 24 heures", "dans les 48 heures", "demain", "nous promettons", "compensation"
- MUST NOT mention internal words: team names, priority labels, category names.
- MUST NOT say the message was sent.
- MUST NOT state any fact that is not in `facts`, the ticket or the approved answer (`scripts/grounding.py` checks this).
- If `needs_human` is `true`, say that a team member will review it personally.

## Examples

English ticket about a late package:
```json
{"id": "T005", "language": "EN", "answer_used": "DEL-01", "draft": "Hello, thank you for contacting us. Order 7011 shipped on October 20 and its tracking has not changed since October 24. When a package has not arrived 14 days after shipping, we ask the carrier to trace it, and yours is past that point. A member of our team will follow up with you. Kind regards, Customer Care Team", "receipt": [{"sentence": "Order 7011 shipped on October 20 and its tracking has not changed since October 24.", "proof": ["order.id", "order.shipped_at", "order.tracking_last_update"]}, {"sentence": "When a package has not arrived 14 days after shipping, we ask the carrier to trace it, and yours is past that point.", "proof": ["DEL-01.2", "order.shipped_at", "ticket"]}, {"sentence": "A member of our team will follow up with you.", "proof": ["STD-NEXT"]}], "status": "waiting_for_approval"}
```

French ticket about a double charge:
```json
{"id": "T016", "language": "FR", "answer_used": "BIL-01", "draft": "Bonjour, merci de nous avoir écrit. Nous voyons deux paiements de 112,30 dollars pour la commande 8812, tous deux le 3 novembre. Notre équipe comparera les deux prélèvements et vous répondra. Un prélèvement en attente peut prendre 3 jours ouvrables à disparaître. Cordialement, L'équipe du service à la clientèle", "receipt": [{"sentence": "Nous voyons deux paiements de 112,30 dollars pour la commande 8812, tous deux le 3 novembre.", "proof": ["charge.1", "charge.2", "order.id"]}, {"sentence": "Notre équipe comparera les deux prélèvements et vous répondra.", "proof": ["BIL-01.1"]}, {"sentence": "Un prélèvement en attente peut prendre 3 jours ouvrables à disparaître.", "proof": ["BIL-01.2"]}], "status": "waiting_for_approval"}
```

## You know it worked when
`scripts/check_reply.py` prints no `BAD` line for this ticket.
