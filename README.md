# Bilingual support triage

**For Canadian support teams: replies in English and French, with proof you can check before sending.**

**Live demo:** https://josh3311.github.io/bilingual-triage-icm/ (no sign in)

## What it is for

A support team wants AI help with replies, but cannot let it make up an order status, a date or a refund. Here Claude writes from the company's approved answers and the customer's records, scripts check the draft, and a person decides. Nothing in this project can send a message.

## Try to break it

In the live demo, step 3 lets you edit the drafted reply. The checks in `docs/triage.js` run in your browser as you type: add "You'll get a $50 refund tomorrow" and that sentence turns red with the reason, and approval locks. The drafts come from a recorded run; only the checks are live. Any new or changed sentence is blocked because it has no recorded proof, so a true sentence you type is blocked too. The checks cannot judge meaning.

## How it works

| Step | Folder | Who does it | What happens |
|---|---|---|---|
| 1 | `01_intake` | Script | Rejects incomplete tickets and tags English or French |
| 2 | `02_classify` | Claude, then a script | Picks a category and a priority |
| 3 | `03_route` | Script | Sends the ticket to one team |
| 4 | `04_lookup` | Script | Finds the customer, order and charges |
| 5 | `05_reply` | Claude, then a script | Reads the mapping and one approved answer, drafts 3 to 5 sentences, and checks them |
| 6 | `06_audit` | Script | Checks a fixed sample of 20 tickets. All 20 must pass |
| Then | | A person | Approves or returns each draft |

Each folder has a `CONTEXT.md` with that step's rules, so Claude reads only the step it is on. This layout is called ICM. `CLAUDE.md` is the map.

## Approved answers

`answers/` holds the company's answers to questions customers have asked before, in English and French. `answers/mapping.md` says which file and which answer covers each kind of question. Claude reads the mapping, then only that answer, so it does not guess or read everything. There is no database search or RAG: it is plain files a person can read and edit.

- Company rules come from the approved answer. Customer facts (dates, amounts, status) come from the records.
- Every draft names its answer, for example `BIL-01`, so a person can compare them.
- If no answer covers a ticket, the draft is a fixed holding note and a person takes it.

The company and the answers are made up for this demo.

## The proof receipt

Every sentence of a draft names where it came from: a customer record, the customer's own message, a sentence of the approved answer, a standard line, or the holding note. Only greetings and sign-offs need none.

`scripts/receipt.py` locks approval when a sentence has no proof, names proof that does not exist for that ticket, or contains a number, amount or date that is not in the proof it names. It works the same in English and French.

It cannot tell whether a sentence means the same as its source. A wrong claim with no numbers, pointed at a real source, passes (there is a test that shows this). That is why the page puts the two side by side.

## What the draft checks catch

- A reply that names no approved answer, or the wrong one. The script works out the right one with keyword rules, and it cannot tell whether the wording follows the answer

- A number, date or amount that is not in the records or the ticket
- A wrong order status, or a billing or delivery reply with no order number
- A promise such as "refund" or "within 24 hours"
- A claim that something was already done, such as "we have cancelled your order"
- The wrong language, the wrong length, or an internal team name

These are pattern rules, so they do not understand every sentence. A person still reads each reply.

## Run it

Python 3.10 or newer. Nothing to install.

```bash
python3 scripts/run_intake.py 2026-12-27_01
python3 scripts/check_classification.py 2026-12-27_01
python3 scripts/route_ticket.py 2026-12-27_01
python3 scripts/lookup_records.py 2026-12-27_01
python3 scripts/check_reply.py 2026-12-27_01
python3 scripts/audit_sample.py 2026-12-27_01     # AUDIT PASS 20/20
python3 -m unittest discover -s tests             # 49 tests
python3 -m http.server -d docs                    # the demo, at http://localhost:8000
```

To run it with Claude, open this folder in Claude Code, copy `skills/` into your skills folder, and work through the steps in order.

## About the demo

The 30 tickets and all records are invented. Claude wrote the classifications and drafts in recorded runs: drafts in `runs/2026-12-27_01/`, reusing the classifications from `runs/2026-11-15_01/`. The older run is kept as it was, from before the approved answers, so it does not pass the new check. The checks run live in your browser from `docs/triage.js`, a JavaScript copy of the Python scripts, and a test proves they give the same answers. The run shows how the workflow behaves, not how accurate it would be on real tickets.

## Folders

```
01_intake ... 06_audit   one folder per step
skills/                  triage-ticket and draft-reply
scripts/                 the checks, standard library only
answers/                 mapping.md and the approved answers
data/                    categories, teams, sample tickets, records
runs/                    one folder per run
docs/                    the demo page
tests/                   unit tests, JavaScript parity test, browser test
```
