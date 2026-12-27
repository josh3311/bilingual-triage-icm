# Bilingual support triage

Support replies in English and French, fact-checked before a person approves them.

**Live demo:** https://josh3311.github.io/bilingual-triage-icm/ (no sign in)

## What it is for

A support team wants AI help with replies, but cannot let it make up an order status, a date or a refund. Here Claude only writes from facts looked up in the records, scripts check the draft, and a person decides. Nothing in this project can send a message.

## How it works

| Step | Folder | Who does it | What happens |
|---|---|---|---|
| 1 | `01_intake` | Script | Rejects incomplete tickets and tags English or French |
| 2 | `02_classify` | Claude, then a script | Picks a category and a priority |
| 3 | `03_route` | Script | Sends the ticket to one team |
| 4 | `04_lookup` | Script | Finds the customer, order, charges and policy |
| 5 | `05_reply` | Claude, then a script | Drafts 3 to 5 sentences and checks them |
| 6 | `06_audit` | Script | Checks a fixed sample of 20 tickets. All 20 must pass |
| Then | | A person | Approves or returns each draft |

Each folder has a `CONTEXT.md` with that step's rules, so Claude reads only the step it is on. This layout is called ICM. `CLAUDE.md` is the map.

## What the draft checks catch

- A number, date or amount that is not in the records or the ticket
- A wrong order status, or a billing or delivery reply with no order number
- A promise such as "refund" or "within 24 hours"
- A claim that something was already done, such as "we have cancelled your order"
- The wrong language, the wrong length, or an internal team name

These are pattern rules, so they do not understand every sentence. A person still reads each reply.

## Run it

Python 3.10 or newer. Nothing to install.

```bash
python3 scripts/run_intake.py 2026-11-15_01
python3 scripts/check_classification.py 2026-11-15_01
python3 scripts/route_ticket.py 2026-11-15_01
python3 scripts/lookup_records.py 2026-11-15_01
python3 scripts/check_reply.py 2026-11-15_01
python3 scripts/audit_sample.py 2026-11-15_01     # AUDIT PASS 20/20
python3 -m unittest discover -s tests             # 36 tests
python3 -m http.server -d docs                    # the demo, at http://localhost:8000
```

To run it with Claude, open this folder in Claude Code, copy `skills/` into your skills folder, and work through the steps in order.

## About the demo

The 30 tickets and all records are invented. Claude wrote the classifications and drafts in one recorded run (`runs/2026-11-15_01/`). The checks run live in your browser from `docs/triage.js`, a JavaScript copy of the Python scripts, and a test proves they give the same answers. The run shows how the workflow behaves, not how accurate it would be on real tickets.

## Folders

```
01_intake ... 06_audit   one folder per step
skills/                  triage-ticket and draft-reply
scripts/                 the checks, standard library only
data/                    categories, teams, sample tickets, records
runs/                    one folder per run
docs/                    the demo page
tests/                   unit tests, JavaScript parity test, browser test
```
