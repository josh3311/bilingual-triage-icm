// Prints JSON the Python parity test compares against. Usage: node tests/js_parity.js
const fs = require("fs");
const path = require("path");
const T = require("../docs/triage.js");
const data = JSON.parse(fs.readFileSync(path.join(__dirname, "../docs/data/run.json"), "utf8"));
const bad = JSON.parse(fs.readFileSync(path.join(__dirname, "bad_tickets.json"), "utf8"));
const rows = T.buildRows(data);
const seen = new Set();
const badOut = bad.map((t) => { const r = T.validate(t, seen); if (!r) seen.add(t.id); return r; });
const audit = T.audit(rows, data.config, data.routing, data.words, data.answers);
const replyProblems = rows.map((r) => T.replyProblems(r, data.config, data.routing, data.words, data.answers));
// A draft that invents an amount must fail the fact check in JavaScript too.
const t1 = rows.find((r) => r.id === "T001");
const invented = T.groundingProblems(Object.assign({}, t1, { draft: t1.draft.replace("64.50", "74.50") }), data.answers);
// The other fact rules, in both languages, must also match Python.
const variant = (id, from, to) => {
  const row = rows.find((r) => r.id === id);
  return T.groundingProblems(Object.assign({}, row, { draft: from ? row.draft.replace(from, to) : row.draft + to }), data.answers);
};
const caught = [
  variant("T001", "November 1", "March 1"),
  variant("T002", "30 octobre", "30 juin"),
  variant("T001", "64.50 dollars", "1 dollars"),
  variant("T001", "", " We have cancelled your order."),
  variant("T002", "", " Nous avons annulé votre commande."),
];
// The approved answer check: none named, a wrong one, a made-up one, and a changed holding note.
const answered = (id, change) => T.answerProblems(Object.assign({}, rows.find((r) => r.id === id), change), data.answers);
const answerCaught = [
  answered("T001", { answer_used: "" }),
  answered("T001", { answer_used: "DEL-01" }),
  answered("T001", { answer_used: "BIL-99" }),
  answered("T022", { draft: "Bonjour. Nous allons vous rembourser. Cordialement." }),
];
// The receipt: an added sentence, a changed date, and proof that does not exist for the ticket.
const r1 = rows.find((r) => r.id === "T001");
const receiptOf = (change) => T.receiptProblems(Object.assign({}, r1, change), data.answers);
const receiptCaught = [
  receiptOf({ draft: r1.draft + " We will add a credit to your account." }),
  receiptOf({ receipt: r1.receipt.map((e) => ({ sentence: e.sentence, proof: ["ticket"] })) }),
  receiptOf({ receipt: r1.receipt.map((e) => ({ sentence: e.sentence, proof: ["DEL-01.1"] })) }),
];
const receiptTable = rows.map((r) => T.receiptRows(r, data.answers));
const rnd = T.mulberry32(42);
console.log(JSON.stringify({
  languages: rows.map((r) => r.language),
  teams: rows.map((r) => r.team),
  facts: rows.map((r) => r.facts),
  needs_human: rows.map((r) => r.needs_human),
  sampled: audit.sampled_ids,
  verdict: audit.verdict,
  passed: audit.passed_count,
  reply_problem_count: replyProblems.filter((p) => p.length).length,
  bad_ticket_reasons: badOut,
  invented_problems: invented,
  caught: caught,
  answer_caught: answerCaught,
  receipt_caught: receiptCaught,
  receipt_rows: receiptTable,
  random: [rnd(), rnd(), rnd()].map((x) => Number(x.toFixed(6))),
}));
