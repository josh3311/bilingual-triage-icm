"""Tests for the checking scripts. Run with: python -m unittest discover -s tests -v

These prove the checks catch real mistakes, not only that the happy path passes.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import answers  # noqa: E402
import audit_sample  # noqa: E402
import check_classification  # noqa: E402
import check_reply  # noqa: E402
import grounding  # noqa: E402
import lookup_records  # noqa: E402
import receipt  # noqa: E402
import records  # noqa: E402
from common import config, load_json, mulberry32, routing, seeded_sample  # noqa: E402
from detect_language import detect  # noqa: E402
from route_ticket import route_all  # noqa: E402
from validate_ticket import validate_all  # noqa: E402

RUN = "2026-12-27_01"
CFG = config()
TABLE = routing()


def reply_items():
    return load_json(ROOT / "runs" / RUN / "05_reply.json")


class TestIntake(unittest.TestCase):
    def test_bad_tickets_are_rejected_with_reasons(self):
        valid, rejected = validate_all(load_json(ROOT / "tests" / "bad_tickets.json"))
        self.assertEqual([t["id"] for t in valid], ["T101", "T106"])
        reasons = [r["reason"] for r in rejected]
        self.assertEqual(len(rejected), 6)
        self.assertTrue(any("missing or empty field body" in r for r in reasons))
        self.assertTrue(any("body must be 10 to 2000" in r for r in reasons))
        self.assertTrue(any("duplicate id" in r for r in reasons))
        self.assertTrue(any("id must be T plus 3 digits" in r for r in reasons))
        self.assertTrue(any("not a real date" in r for r in reasons))
        self.assertTrue(any("customer_id must be C plus 3 digits" in r for r in reasons))

    def test_all_30_sample_tickets_are_valid(self):
        valid, rejected = validate_all(load_json(ROOT / "data" / "sample_tickets.json"))
        self.assertEqual((len(valid), len(rejected)), (30, 0))

    def test_language_detection_matches_the_sample_set(self):
        # By design odd ids are English and even ids are French.
        for ticket in load_json(ROOT / "data" / "sample_tickets.json"):
            expected = "EN" if int(ticket["id"][1:]) % 2 == 1 else "FR"
            self.assertEqual(detect(ticket["subject"] + " " + ticket["body"])[0], expected, ticket["id"])

    def test_language_tie_is_english_with_low_confidence(self):
        self.assertEqual(detect("12345"), ("EN", "low"))


class TestClassification(unittest.TestCase):
    def setUp(self):
        self.ids = {t["id"] for t in load_json(ROOT / "runs" / RUN / "01_intake.json")}
        self.item = copy.deepcopy(load_json(ROOT / "runs" / RUN / "02_classify.json")[0])

    def test_valid_item_has_no_problems(self):
        self.assertEqual(check_classification.problems(self.item, self.ids, CFG), [])

    def test_invented_category_is_caught(self):
        self.item["category"] = "shipping"
        self.assertTrue(check_classification.problems(self.item, self.ids, CFG))

    def test_bad_priority_and_flag_are_caught(self):
        self.item["priority"] = "P9"
        self.item["needs_human"] = "yes"
        self.assertEqual(len(check_classification.problems(self.item, self.ids, CFG)), 2)


class TestRouting(unittest.TestCase):
    def test_every_category_has_exactly_one_team(self):
        for category in CFG["categories"]:
            self.assertIn(category, TABLE)

    def test_unknown_category_is_never_guessed(self):
        routed, unknown = route_all([{"id": "T001", "category": "shipping", "priority": "P2"}], TABLE)
        self.assertEqual((routed, unknown), ([], ["T001"]))

    def test_p1_is_marked_urgent(self):
        routed, _ = route_all([{"id": "T001", "category": "billing", "priority": "P1"}], TABLE)
        self.assertTrue(routed[0]["urgent"])
        self.assertEqual(routed[0]["team"], "Billing Team")


class TestReplyChecks(unittest.TestCase):
    def setUp(self):
        self.item = copy.deepcopy(reply_items()[0])

    def test_recorded_drafts_all_pass(self):
        for item in reply_items():
            self.assertEqual(check_reply.problems(item, CFG), [], item["id"])

    def test_wrong_language_is_caught(self):
        french = next(i for i in reply_items() if i["language"] == "FR")
        broken = {**self.item, "draft": french["draft"]}
        self.assertTrue(any("language" in p for p in check_reply.problems(broken, CFG)))

    def test_banned_promise_is_caught(self):
        self.item["draft"] = "Hello, thank you for contacting us. We promise a refund within 24 hours. Kind regards, Customer Care Team"
        found = " ".join(check_reply.problems(self.item, CFG))
        self.assertIn("banned promise phrase", found)

    def test_internal_team_name_is_caught(self):
        self.item["draft"] = "Hello, thank you for contacting us. Our Billing Team will answer you. Kind regards, Customer Care Team"
        self.assertIn("internal words", " ".join(check_reply.problems(self.item, CFG)))

    def test_sentence_count_limits(self):
        self.item["draft"] = "Hello. Thank you."
        self.assertTrue(any("sentences" in p for p in check_reply.problems(self.item, CFG)))

    def test_draft_must_wait_for_approval(self):
        self.item["status"] = "approved"
        self.assertTrue(any("waiting_for_approval" in p for p in check_reply.problems(self.item, CFG)))


class TestLookup(unittest.TestCase):
    def setUp(self):
        self.db = records.build_db()
        self.routed = {t["id"]: t for t in load_json(ROOT / "runs" / RUN / "03_route.json")}

    def facts(self, ticket_id):
        return records.find_facts(self.routed[ticket_id], self.db)

    def wanted(self, ticket_id):
        found = answers.expected({**self.routed[ticket_id], "facts": self.facts(ticket_id)})
        return found["id"] if found else answers.NONE

    def test_named_order_is_found_with_its_two_equal_payments(self):
        f = self.facts("T001")
        self.assertEqual((f["status"], f["order"]["id"], len(f["charges"])), ("found", 5521, 2))
        self.assertEqual(self.wanted("T001"), "BIL-01")

    def test_a_locked_account_is_read_from_the_records(self):
        f = self.facts("T003")
        self.assertEqual((f["customer"]["account_status"], f["customer"]["locked_since"]), ("locked", "2026-11-02"))
        self.assertEqual(self.wanted("T003"), "ACC-01")

    def test_unknown_customer_is_not_found_and_flagged_for_a_person(self):
        self.assertEqual(self.facts("T026")["status"], "not_found")
        out = lookup_records.lookup_all([self.routed["T026"]], self.db)
        self.assertTrue(out[0]["needs_human"])

    def test_customers_only_see_their_own_orders(self):
        item = {**self.routed["T001"], "customer_id": "C002"}
        f = records.find_facts(item, self.db)
        self.assertNotEqual(f["order"]["id"], 5521)


class TestApprovedAnswers(unittest.TestCase):
    def setUp(self):
        self.book = answers.load()
        self.items = {i["id"]: copy.deepcopy(i) for i in reply_items()}

    def check(self, ticket_id):
        return " ".join(check_reply.problems(self.items[ticket_id], CFG))

    def test_every_mapped_answer_exists_in_its_file_in_both_languages(self):
        mapped = {m["answer"] for m in self.book["mapping"].values()} - {answers.NONE}
        self.assertEqual(mapped, set(self.book["entries"]))
        for topic, row in self.book["mapping"].items():
            if row["answer"] != answers.NONE:
                entry = self.book["entries"][row["answer"]]
                self.assertEqual(entry["file"], row["file"], topic)
                self.assertTrue(entry["EN"] and entry["FR"], row["answer"])
        self.assertTrue(self.book["holding"]["EN"] and self.book["holding"]["FR"])

    def test_every_topic_the_script_can_pick_is_in_the_mapping(self):
        source = (ROOT / "scripts" / "answers.py").read_text(encoding="utf-8")
        body = source[source.index("def pick_topic"):source.index("def expected")]
        import re
        topics = set(re.findall(r'"([a-z]+_[a-z_]+|receipt|complaint|general)"', body))
        topics -= {"account_access", "account_status", "product_issue"}  # categories and record fields, not topics
        self.assertEqual(topics, set(self.book["mapping"]))

    def test_no_approved_answer_contains_a_banned_promise(self):
        for answer_id, entry in self.book["entries"].items():
            for language in ("EN", "FR"):
                self.assertEqual(check_reply.banned_hits(entry[language], CFG), [], answer_id)

    def test_a_reply_that_names_no_answer_fails(self):
        del self.items["T001"]["answer_used"]
        self.assertIn("no approved answer named", self.check("T001"))

    def test_a_reply_that_names_the_wrong_answer_fails(self):
        self.items["T001"]["answer_used"] = "DEL-01"
        self.assertIn("wrong approved answer: DEL-01, this ticket needs BIL-01", self.check("T001"))

    def test_a_reply_that_names_a_made_up_answer_fails(self):
        self.items["T001"]["answer_used"] = "BIL-99"
        self.assertIn("does not exist", self.check("T001"))

    def test_no_match_goes_to_a_person_with_the_holding_note(self):
        for ticket_id in ("T021", "T022"):
            item = self.items[ticket_id]
            self.assertEqual((item["answer_used"], item["needs_human"]), (answers.NONE, True))
            self.assertEqual(self.check(ticket_id), "")
        self.items["T022"]["draft"] = "Bonjour, merci de nous avoir écrit. Votre dossier est réglé. Cordialement, L'équipe"
        self.assertIn("holding note", self.check("T022"))
        self.items["T021"]["needs_human"] = False
        self.assertIn("must go to a person", self.check("T021"))

    def test_audit_check_9_fails_on_a_wrong_answer(self):
        items = list(self.items.values())
        target = audit_sample.audit(items, CFG, TABLE)["sampled_ids"][0]
        self.items[target]["answer_used"] = "BIL-99"
        result = audit_sample.audit(items, CFG, TABLE)
        self.assertEqual(next(r for r in result["results"] if not r["passed"])["failed_checks"], [9])


class TestReceipt(unittest.TestCase):
    def setUp(self):
        self.book = answers.load()
        self.items = {i["id"]: copy.deepcopy(i) for i in reply_items()}

    def found(self, item):
        return " ".join(receipt.problems(item, self.book))

    def test_every_recorded_sentence_has_proof_in_both_languages(self):
        for item in self.items.values():
            self.assertEqual(receipt.problems(item, self.book), [], item["id"])

    def test_an_unsupported_sentence_is_caught_only_by_the_receipt(self):
        for ticket_id, sentence in [("T001", "We will add a credit to your account."), ("T002", "Nous ajouterons un crédit à votre compte.")]:
            item = self.items[ticket_id]
            sentences = receipt.split(item["draft"])
            sentences[-2] = sentence
            item["draft"] = " ".join(sentences)
            found = check_reply.problems(item, CFG)
            self.assertEqual(found, ["no proof for: " + sentence], ticket_id)

    def test_a_changed_sentence_loses_its_proof(self):
        item = self.items["T001"]
        item["draft"] = item["draft"].replace("November 1", "June 1")
        self.assertIn("no proof for", self.found(item))

    def test_a_date_that_is_not_in_the_named_proof_fails(self):
        item = self.items["T001"]
        item["receipt"][0]["proof"] = ["order.id"]
        self.assertIn("number or date not in its proof", self.found(item))

    def test_proof_from_another_answer_does_not_count(self):
        item = self.items["T001"]
        item["receipt"][1]["proof"] = ["DEL-01.1"]
        self.assertIn("proof not found for this ticket: DEL-01.1", self.found(item))

    def test_only_greetings_and_sign_offs_need_no_proof(self):
        self.assertEqual(len(self.book["plain"]), 4)
        row = receipt.rows(self.items["T001"], self.book)
        self.assertEqual([r["plain"] for r in row], [True, False, False, False, True])

    def test_the_limit_wording_is_not_judged(self):
        # A wrong claim with no numbers, pointed at a real source, passes. A person has to read it.
        item = self.items["T001"]
        claim = "Our team will send you a new item."
        item["draft"] = item["draft"].replace(item["receipt"][1]["sentence"], claim)
        item["receipt"][1]["sentence"] = claim
        self.assertEqual(receipt.problems(item, self.book), [])


class TestGrounding(unittest.TestCase):
    def setUp(self):
        self.items = {i["id"]: copy.deepcopy(i) for i in reply_items()}

    def test_recorded_drafts_are_grounded(self):
        for item in self.items.values():
            self.assertEqual(grounding.problems(item), [], item["id"])

    def test_an_invented_amount_is_caught(self):
        item = self.items["T001"]
        item["draft"] = item["draft"].replace("64.50", "74.50")
        self.assertIn("74.5", " ".join(grounding.problems(item)))

    def test_a_wrong_status_claim_is_caught(self):
        item = self.items["T015"]
        item["draft"] = item["draft"].replace("has not shipped yet", "is in transit")
        self.assertIn("in transit", " ".join(grounding.problems(item)))

    def test_a_billing_draft_must_name_the_order(self):
        item = self.items["T001"]
        item["draft"] = item["draft"].replace("order 5521", "your order")
        self.assertIn("5521", " ".join(grounding.problems(item)))

    def test_a_wrong_month_is_caught_in_english_and_french(self):
        for ticket_id, real, wrong in [("T001", "November 1", "March 1"), ("T002", "30 octobre", "30 juin")]:
            item = self.items[ticket_id]
            item["draft"] = item["draft"].replace(real, wrong)
            self.assertIn("date not in the records", " ".join(grounding.problems(item)), ticket_id)

    def test_an_amount_borrowed_from_a_date_is_caught(self):
        item = self.items["T001"]
        item["draft"] = item["draft"].replace("64.50 dollars", "1 dollars")
        self.assertIn("amount not in the records", " ".join(grounding.problems(item)))

    def test_a_claim_that_something_was_already_done_is_caught(self):
        for ticket_id, sentence in [("T001", " We have cancelled your order."), ("T002", " Nous avons annulé votre commande.")]:
            item = self.items[ticket_id]
            item["draft"] += sentence
            self.assertIn("already taken", " ".join(grounding.problems(item)), ticket_id)

    def test_amounts_match_by_value_not_by_spelling(self):
        self.assertEqual(grounding.normalize("54,00"), grounding.normalize("54.0"))

    def test_audit_check_8_fails_on_an_invented_fact_and_points_at_the_reply_stage(self):
        items = copy.deepcopy(reply_items())
        sampled = audit_sample.audit(items, CFG, TABLE)["sampled_ids"]
        target = next(i for i in items if i["id"] == sampled[0] and i.get("facts", {}).get("order"))
        target["draft"] = target["draft"].replace(str(target["facts"]["order"]["id"]), "9999")
        result = audit_sample.audit(items, CFG, TABLE)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn(8, next(r for r in result["results"] if not r["passed"])["failed_checks"])
        self.assertEqual(audit_sample.STAGE_FOR_CHECK[8], "05_reply")


class TestAudit(unittest.TestCase):
    def test_recorded_run_passes_20_of_20(self):
        result = audit_sample.audit(reply_items(), CFG, TABLE)
        self.assertEqual((result["verdict"], result["passed_count"], result["sample_size"]), ("PASS", 20, 20))

    def test_wrong_team_makes_the_audit_fail_and_names_the_stage(self):
        items = copy.deepcopy(reply_items())
        sampled = audit_sample.audit(items, CFG, TABLE)["sampled_ids"]
        target = next(i for i in items if i["id"] == sampled[0])
        target["team"] = "Technical Support" if target["team"] != "Technical Support" else "Billing Team"
        result = audit_sample.audit(items, CFG, TABLE)
        self.assertEqual(result["verdict"], "FAIL")
        failing = next(r for r in result["results"] if not r["passed"])
        self.assertIn(4, failing["failed_checks"])
        self.assertEqual(audit_sample.STAGE_FOR_CHECK[4], "03_route")

    def test_sample_is_reproducible(self):
        ids = [i["id"] for i in reply_items()]
        self.assertEqual(seeded_sample(ids, 20, 42), seeded_sample(list(reversed(ids)), 20, 42))
        self.assertEqual(len(set(seeded_sample(ids, 20, 42))), 20)

    def test_random_generator_is_stable(self):
        # Reference values from the JavaScript version used by the website, so both pick the same sample.
        rnd = mulberry32(42)
        self.assertEqual([round(rnd(), 6) for _ in range(3)], [0.601104, 0.448291, 0.852466])


if __name__ == "__main__":
    unittest.main()


class TestJavaScriptParity(unittest.TestCase):
    """The website runs a JavaScript copy of the scripts. It must give the same answers as Python."""

    def test_js_matches_python(self):
        import json
        import shutil
        import subprocess

        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        out = subprocess.run([node, str(ROOT / "tests" / "js_parity.js")], capture_output=True, text=True, check=True)
        js = json.loads(out.stdout)
        items = reply_items()
        self.assertEqual(js["languages"], [i["language"] for i in items])
        self.assertEqual(js["teams"], [i["team"] for i in items])
        py_audit = audit_sample.audit(items, CFG, TABLE)
        self.assertEqual(js["sampled"], py_audit["sampled_ids"])
        self.assertEqual((js["verdict"], js["passed"]), (py_audit["verdict"], py_audit["passed_count"]))
        self.assertEqual(js["reply_problem_count"], 0)
        self.assertEqual(js["facts"], [i["facts"] for i in load_json(ROOT / "runs" / RUN / "04_lookup.json")])
        self.assertEqual(js["needs_human"], [i["needs_human"] for i in load_json(ROOT / "runs" / RUN / "04_lookup.json")])
        self.assertEqual(js["invented_problems"], grounding.problems({**items[0], "draft": items[0]["draft"].replace("64.50", "74.50")}))
        by_id = {i["id"]: i for i in items}
        cases = [("T001", "November 1", "March 1"), ("T002", "30 octobre", "30 juin"), ("T001", "64.50 dollars", "1 dollars"),
                 ("T001", "", " We have cancelled your order."), ("T002", "", " Nous avons annulé votre commande.")]
        expected = [grounding.problems({**by_id[i], "draft": by_id[i]["draft"].replace(a, b) if a else by_id[i]["draft"] + b})
                    for i, a, b in cases]
        self.assertTrue(all(expected))
        self.assertEqual(js["caught"], expected)
        _, rejected = validate_all(load_json(ROOT / "tests" / "bad_tickets.json"))
        self.assertEqual([r for r in js["bad_ticket_reasons"] if r], [r["reason"] for r in rejected])
        self.assertEqual(js["random"], [0.601104, 0.448291, 0.852466])
        changes = [("T001", {"answer_used": ""}), ("T001", {"answer_used": "DEL-01"}), ("T001", {"answer_used": "BIL-99"}),
                   ("T022", {"draft": "Bonjour. Nous allons vous rembourser. Cordialement."})]
        r1 = by_id["T001"]
        changes = [{"draft": r1["draft"] + " We will add a credit to your account."},
                   {"receipt": [{**e, "proof": ["ticket"]} for e in r1["receipt"]]},
                   {"receipt": [{**e, "proof": ["DEL-01.1"]} for e in r1["receipt"]]}]
        self.assertEqual(js["receipt_caught"], [receipt.problems({**r1, **c}) for c in changes])
        self.assertTrue(all(js["receipt_caught"]))
        self.assertEqual(js["receipt_rows"], [receipt.rows(i) for i in items])
        changes = [("T001", {"answer_used": ""}), ("T001", {"answer_used": "DEL-01"}), ("T001", {"answer_used": "BIL-99"}),
                   ("T022", {"draft": "Bonjour. Nous allons vous rembourser. Cordialement."})]
        self.assertEqual(js["answer_caught"], [answers.problems({**by_id[i], **change}) for i, change in changes])
