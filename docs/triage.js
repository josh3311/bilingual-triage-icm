/* JavaScript copy of the checking scripts in scripts/. No AI here, only plain rules.
   Each function matches its Python twin, and tests/test_js_parity.py checks they agree. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Triage = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // ---- scripts/common.py: seeded random sample -------------------------------------------
  function mulberry32(seed) {
    let a = seed | 0;
    return function () {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function seededSample(ids, size, seed) {
    const list = ids.slice().sort();
    const rnd = mulberry32(seed);
    for (let i = list.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      const tmp = list[i];
      list[i] = list[j];
      list[j] = tmp;
    }
    return list.slice(0, size);
  }

  // ---- scripts/detect_language.py --------------------------------------------------------
  const TOKEN = /[a-zà-ÿœ]+(?:['’][a-zà-ÿœ]+)?/g;
  const ACCENT = /[à-ÿœ]/;
  const APOSTROPHE = /['’]/;

  function score(text, words) {
    const fr = new Set(words.fr_words);
    const en = new Set(words.en_words);
    const elision = new Set(words.fr_elision);
    let frScore = 0;
    let enScore = 0;
    for (const token of text.toLowerCase().match(TOKEN) || []) {
      let parts = token.split(APOSTROPHE);
      if (parts.length === 2 && elision.has(parts[0])) {
        frScore += 1;
        parts = parts.slice(1);
      }
      for (const part of parts) {
        if (fr.has(part)) frScore += 1;
        else if (en.has(part)) enScore += 1;
      }
      if (ACCENT.test(token)) frScore += 1;
    }
    return { fr: frScore, en: enScore };
  }

  function detect(text, words) {
    const s = score(text, words);
    if (s.fr === s.en) return { language: "EN", confidence: "low", fr: s.fr, en: s.en };
    return {
      language: s.fr > s.en ? "FR" : "EN",
      confidence: Math.abs(s.fr - s.en) >= 2 ? "high" : "low",
      fr: s.fr,
      en: s.en,
    };
  }

  // ---- scripts/validate_ticket.py --------------------------------------------------------
  function validate(ticket, seen) {
    if (ticket === null || typeof ticket !== "object" || Array.isArray(ticket)) return "ticket is not an object";
    for (const f of ["id", "subject", "body", "received_at", "customer_id"]) {
      if (typeof ticket[f] !== "string" || ticket[f].trim() === "") return "missing or empty field " + f;
    }
    if (!/^T\d{3}$/.test(ticket.id)) return "id must be T plus 3 digits";
    if (!/^C\d{3}$/.test(ticket.customer_id)) return "customer_id must be C plus 3 digits";
    if (seen.has(ticket.id)) return "duplicate id";
    if (ticket.subject.length < 1 || ticket.subject.length > 120) return "subject must be 1 to 120 characters";
    if (ticket.body.length < 10 || ticket.body.length > 2000) return "body must be 10 to 2000 characters";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(ticket.received_at)) return "received_at must look like YYYY-MM-DD";
    const [y, m, d] = ticket.received_at.split("-").map(Number);
    const date = new Date(Date.UTC(y, m - 1, d));
    if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) {
      return "received_at is not a real date";
    }
    return null;
  }

  // ---- scripts/check_classification.py ---------------------------------------------------
  function classificationProblems(item, cfg) {
    const found = [];
    if (!cfg.categories.includes(item.category)) found.push("category '" + item.category + "' is not allowed");
    if (!cfg.priorities.includes(item.priority)) found.push("priority '" + item.priority + "' is not allowed");
    if (typeof item.needs_human !== "boolean") found.push("needs_human must be true or false");
    if (typeof item.reason !== "string" || item.reason.trim() === "") found.push("reason is empty");
    return found;
  }

  // ---- scripts/route_ticket.py -----------------------------------------------------------
  function route(item, table) {
    const team = table[item.category];
    if (team === undefined) return null; // never guess a team
    return { team: team, urgent: item.priority === "P1" };
  }

  // ---- scripts/check_reply.py ------------------------------------------------------------
  function sentenceCount(text) {
    return text.trim().split(/(?<=[.!?])\s+/).filter(Boolean).length;
  }

  function bannedHits(text, cfg) {
    const lowered = text.toLowerCase();
    const hits = new Set();
    for (const lang of Object.keys(cfg.banned_phrases)) {
      for (const phrase of cfg.banned_phrases[lang]) if (lowered.includes(phrase)) hits.add(phrase);
    }
    return Array.from(hits).sort();
  }

  function internalWords(text, table) {
    const lowered = text.toLowerCase();
    const found = Object.values(table).filter((team) => lowered.includes(team.toLowerCase()));
    if (/\bP[123]\b/.test(text)) found.push("a priority label");
    return found;
  }


  // ---- scripts/answers.py and records.py (stage 04 lookup, over plain arrays instead of SQLite) ---------------
  const ORDER_CATEGORIES = ["billing", "delivery", "product_issue", "other"];

  function pickTopic(item, customer, order, charges) {
    const text = (item.subject + " " + item.body).toLowerCase();
    if (/sunday|dimanche/.test(text)) return "sunday_delivery";
    if (/opening hours|heures d.ouverture/.test(text)) return "holiday_hours";
    if (/\breturn|retour/.test(text)) return "return_policy";
    if (/receipt|(?:\bun|\ble|\bmon|\bdu) reçu\b/.test(text)) return "receipt";
    if (/adresse courriel|email address/.test(text)) return "email_change";
    if (/damaged|abîm|cracked|broken/.test(text)) return "product_defect";
    if (item.category === "billing") {
      const amounts = charges.filter((c) => c.kind === "payment").map((c) => c.amount);
      return amounts.length !== new Set(amounts).size ? "double_charge" : "billing_line";
    }
    if (item.category === "delivery") return order && order.status === "processing" ? "address_change" : "late_delivery";
    if (item.category === "account_access") return customer && customer.account_status === "locked" ? "locked_account" : "password_reset";
    if (item.category === "product_issue") return /\bapp\b|application/.test(text) ? "app_issue" : "product_defect";
    if (item.category === "complaint") return "complaint";
    return "general";
  }

  function findFacts(item, records) {
    const customer = records.customers.find((c) => c.id === item.customer_id) || null;
    let order = null;
    let charges = [];
    if (customer && ORDER_CATEGORIES.includes(item.category)) {
      const mine = records.orders.filter((o) => o.customer_id === customer.id);
      const numbers = (item.subject + " " + item.body).match(/\b\d{4}\b/g) || [];
      for (const n of numbers) {
        order = mine.find((o) => o.id === Number(n)) || null;
        if (order) break;
      }
      if (!order && mine.length) {
        order = mine.slice().sort((a, b) => (a.placed_at < b.placed_at ? 1 : a.placed_at > b.placed_at ? -1 : b.id - a.id))[0];
      }
    }
    if (order) {
      charges = records.charges
        .filter((c) => c.order_id === order.id)
        .sort((a, b) => (a.charged_at < b.charged_at ? -1 : a.charged_at > b.charged_at ? 1 : a.id < b.id ? -1 : 1))
        .map((c) => ({ id: c.id, amount: c.amount, charged_at: c.charged_at, kind: c.kind, description: c.description }));
    }
    let status = "found";
    if (!customer) status = "not_found";
    else if ((item.category === "billing" || item.category === "delivery") && !order) status = "partial";
    return { status: status, customer: customer, order: order, charges: charges };
  }

  // ---- scripts/answers.py: the approved answers. `book` is what answers.load() returns --------
  const NONE = "NONE";

  function expectedAnswer(item, book) {
    const f = item.facts || {};
    const topic = pickTopic(item, f.customer, f.order, f.charges || []);
    const id = (book.mapping[topic] || {}).answer || NONE;
    if (id === NONE) return null;
    const entry = book.entries[id];
    return { id: id, title: entry.title, file: entry.file, text: entry[item.language || "EN"] };
  }

  function answerProblems(item, book) {
    const used = item.answer_used;
    if (!used) return ["no approved answer named"];
    const wanted = expectedAnswer(item, book);
    const wantedId = wanted ? wanted.id : NONE;
    if (used !== wantedId) {
      if (used !== NONE && !book.entries[used]) return ["names an approved answer that does not exist: " + used];
      return ["wrong approved answer: " + used + ", this ticket needs " + wantedId];
    }
    const found = [];
    if (!wanted) {
      if ((item.draft || "").trim() !== book.holding[item.language]) found.push("no approved answer covers this, so the reply must be the holding note");
      if (!item.needs_human) found.push("no approved answer covers this, so it must go to a person");
    }
    return found;
  }

  // ---- scripts/grounding.py ----------------------------------------------------------------
  const CLAIMS = [
    [/\bin transit\b|\ben transit\b/i, "in transit", (f) => !!f.order && f.order.tracking_status === "in_transit"],
    [/\b(?:was|were|been) delivered\b|\ba été livré/i, "delivered", (f) => !!f.order && f.order.status === "delivered"],
    [/account (?:is|was|has been) locked|compte (?:est|a été) (?:bloqué|verrouillé)/i, "account locked", (f) => !!f.customer && f.customer.account_status === "locked"],
    [/\b(?:has|have) not shipped\b|pas encore été expédié|pas encore expédié/i, "not shipped yet", (f) => !!f.order && f.order.status === "processing"],
  ];

  function normalizeNumber(token) {
    return String(Number(token.replace(",", ".")));
  }

  function numbersIn(text) {
    return (text.match(/\d+(?:[.,]\d+)?/g) || []).map(normalizeNumber);
  }

  const MONTHS = {
    january: 1, february: 2, march: 3, april: 4, may: 5, june: 6, july: 7, august: 8,
    september: 9, october: 10, november: 11, december: 12,
    janvier: 1, "février": 2, mars: 3, avril: 4, mai: 5, juin: 6, juillet: 7, "août": 8,
    septembre: 9, octobre: 10, novembre: 11, "décembre": 12,
  };
  const EN_DATE = /\b(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})(?:st|nd|rd|th)?\b/gi;
  const FR_DATE = /\b(\d{1,2})(?:er)? (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)/gi;
  const ISO_DATE = /\b\d{4}-(\d{2})-(\d{2})\b/g;
  const AMOUNT = /\$ ?(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?) ?(?:dollars?\b|\$)/gi;
  const ACTION = /\b(?:we have|we've|has been|have been) (?:already )?(?:cancell?ed|refunded|processed|issued|unlocked|reset|replaced|reshipped|updated|changed|fixed|opened)\b|(?:nous avons|a été|ont été) (?:déjà )?(?:annulé|remboursé|débloqué|réinitialisé|remplacé|mis à jour|modifié|corrigé|ouvert)/i;

  const pad = (n) => String(n).padStart(2, "0");
  function datesIn(text) {
    const found = new Set();
    for (const m of text.matchAll(EN_DATE)) found.add(pad(MONTHS[m[1].toLowerCase()]) + "-" + pad(Number(m[2])));
    for (const m of text.matchAll(FR_DATE)) found.add(pad(MONTHS[m[2].toLowerCase()]) + "-" + pad(Number(m[1])));
    for (const m of text.matchAll(ISO_DATE)) found.add(m[1] + "-" + m[2]);
    return found;
  }

  function amountsIn(text) {
    return new Set(Array.from(text.matchAll(AMOUNT), (m) => normalizeNumber(m[1] || m[2])));
  }

  function factText(facts) {
    const omitId = (o) => {
      const copy = Object.assign({}, o || {});
      delete copy.id;
      return copy;
    };
    return JSON.stringify({
      customer: omitId(facts.customer),
      order: facts.order,
      charges: (facts.charges || []).map(omitId),
    });
  }

  function groundingProblems(item, book) {
    const facts = item.facts;
    const draft = item.draft || "";
    if (facts === null || typeof facts !== "object") return ["no lookup result to check the draft against"];
    const found = [];
    const answer = expectedAnswer(item, book);
    const source = [factText(facts), answer ? answer.text : "", item.subject || "", item.body || ""].join(" ");
    const allowed = new Set(numbersIn(source));
    const unknown = Array.from(new Set(numbersIn(draft).filter((n) => !allowed.has(n)))).sort();
    if (unknown.length) found.push("number not in the records or the ticket: " + unknown.join(", "));
    const sourceDates = datesIn(source);
    const wrongDates = Array.from(datesIn(draft)).filter((d) => !sourceDates.has(d)).sort();
    if (wrongDates.length) found.push("date not in the records or the ticket (month-day): " + wrongDates.join(", "));
    const money = (facts.charges || []).map((c) => c.amount).concat(facts.order ? [facts.order.total] : []);
    const allowedAmounts = new Set(money.map((a) => normalizeNumber(String(a))).concat(Array.from(amountsIn(source))));
    const wrongAmounts = Array.from(amountsIn(draft)).filter((a) => !allowedAmounts.has(a)).sort();
    if (wrongAmounts.length) found.push("amount not in the records or the ticket: " + wrongAmounts.join(", "));
    if (ACTION.test(draft)) found.push("says an action was already taken");
    for (const [pattern, label, supported] of CLAIMS) {
      if (pattern.test(draft) && !supported(facts)) found.push("claims '" + label + "' but the records do not say so");
    }
    const order = facts.order;
    if (order && (item.category === "billing" || item.category === "delivery") && !draft.includes(String(order.id))) {
      found.push("draft does not name order " + order.id);
    }
    return found;
  }

  // ---- scripts/receipt.py: every sentence names where it came from ------------------------------
  function splitSentences(text) {
    return (text || "").trim().split(/(?<=[.!?])\s+/).filter(Boolean);
  }

  function money(amount) {
    return Number(amount).toFixed(2) + " dollars";
  }

  function proofSources(item, book) {
    const facts = item.facts || {};
    const c = facts.customer, o = facts.order;
    const out = {};
    if (!c) out["customer.none"] = "no customer record matches " + item.customer_id;
    else if (c.locked_since) out["customer.locked_since"] = "account locked since " + c.locked_since;
    if (o) {
      out["order.id"] = "order " + o.id;
      out["order.status"] = "order status: " + o.status;
      if (o.shipped_at) out["order.shipped_at"] = "shipped " + o.shipped_at;
      if (o.tracking_last_update) {
        out["order.tracking_status"] = "tracking: " + o.tracking_status.replace(/_/g, " ");
        out["order.tracking_last_update"] = "tracking last updated " + o.tracking_last_update;
      }
    }
    (facts.charges || []).forEach((ch, i) => {
      out["charge." + (i + 1)] = ch.kind.replace(/_/g, " ") + " of " + money(ch.amount) + " on " + ch.charged_at + ", " + ch.description;
    });
    out.ticket = (item.subject || "") + ". " + (item.body || "");
    const language = item.language || "EN";
    const answer = expectedAnswer(item, book);
    if (answer) splitSentences(answer.text).forEach((s, i) => (out[answer.id + "." + (i + 1)] = s));
    else out.HOLD = splitSentences(book.holding[language])[1];
    Object.keys(book.standard).forEach((ref) => (out[ref] = book.standard[ref][language]));
    return out;
  }

  function receiptRows(item, book) {
    const available = proofSources(item, book);
    const claimed = {};
    (item.receipt || []).forEach((e) => (claimed[e.sentence] = e.proof));
    return splitSentences(item.draft).map((sentence) => {
      const row = { sentence: sentence, plain: book.plain.includes(sentence), proof: [], problem: null };
      const refs = claimed[sentence] || [];
      if (row.plain) return row;
      const unknown = refs.filter((ref) => !(ref in available));
      row.proof = refs.filter((ref) => ref in available).map((ref) => ({ ref: ref, text: available[ref] }));
      const cited = row.proof.map((p) => p.text).join(" ");
      const missing = (find) => {
        const have = new Set(find(cited));
        return Array.from(find(sentence)).some((x) => !have.has(x));
      };
      if (!refs.length) row.problem = "no proof for: " + sentence;
      else if (unknown.length) row.problem = "proof not found for this ticket: " + unknown.join(", ");
      else if (missing(numbersIn) || missing(datesIn) || missing(amountsIn)) row.problem = "number or date not in its proof: " + sentence;
      return row;
    });
  }

  function receiptProblems(item, book) {
    return receiptRows(item, book).filter((r) => r.problem).map((r) => r.problem);
  }

  function replyProblems(item, cfg, table, words, book) {
    const draft = item.draft;
    if (typeof draft !== "string" || draft.trim() === "") return ["draft is empty"];
    const found = [];
    const count = sentenceCount(draft);
    if (count < 3 || count > 5) found.push("draft has " + count + " sentences, needs 3 to 5");
    if (item.draft_language !== item.language || detect(draft, words).language !== item.language) {
      found.push("draft language does not match ticket language " + item.language);
    }
    const hits = bannedHits(draft, cfg);
    if (hits.length) found.push("banned promise phrase: " + hits.join(", "));
    const leaked = internalWords(draft, table);
    if (leaked.length) found.push("internal words in draft: " + leaked.join(", "));
    answerProblems(item, book).forEach((p) => found.push(p));
    groundingProblems(item, book).forEach((p) => found.push(p));
    receiptProblems(item, book).forEach((p) => found.push(p));
    if (item.status !== "waiting_for_approval") found.push("status must be waiting_for_approval");
    return found;
  }

  // ---- scripts/audit_sample.py -----------------------------------------------------------
  const CHECK_NAMES = {
    1: "language is EN or FR",
    2: "category is one of the 6",
    3: "priority is one of the 3",
    4: "team matches the routing table",
    5: "draft is in the ticket's language",
    6: "no banned phrase and no internal words",
    7: "status is waiting_for_approval",
    8: "every fact in the draft matches the records",
    9: "the draft names the right approved answer",
    10: "every sentence has its proof",
  };
  const STAGE_FOR_CHECK = { 1: "01_intake", 2: "02_classify", 3: "02_classify", 4: "03_route", 5: "05_reply", 6: "05_reply", 7: "05_reply", 8: "05_reply", 9: "05_reply", 10: "05_reply" };

  function failedChecks(t, cfg, table, words, book) {
    const failed = [];
    if (!cfg.languages.includes(t.language)) failed.push(1);
    if (!cfg.categories.includes(t.category)) failed.push(2);
    if (!cfg.priorities.includes(t.priority)) failed.push(3);
    if (table[t.category] !== t.team) failed.push(4);
    const draft = t.draft || "";
    if (draft.trim() === "" || detect(draft, words).language !== t.language || t.draft_language !== t.language) failed.push(5);
    if (bannedHits(draft, cfg).length || internalWords(draft, table).length) failed.push(6);
    if (t.status !== "waiting_for_approval") failed.push(7);
    if (groundingProblems(t, book).length) failed.push(8);
    if (answerProblems(t, book).length) failed.push(9);
    if (receiptProblems(t, book).length) failed.push(10);
    return failed;
  }

  function audit(tickets, cfg, table, words, book) {
    const ids = tickets.map((t) => t.id);
    const sampled = seededSample(ids, Math.min(cfg.sample_size, ids.length), cfg.sample_seed);
    const byId = {};
    tickets.forEach((t) => (byId[t.id] = t));
    const results = sampled.map((id) => {
      const failed = failedChecks(byId[id], cfg, table, words, book);
      return { id: id, passed: failed.length === 0, failed_checks: failed };
    });
    const passed = results.filter((r) => r.passed).length;
    return {
      sample_size: sampled.length,
      seed: cfg.sample_seed,
      sampled_ids: sampled,
      results: results,
      passed_count: passed,
      verdict: passed === sampled.length ? "PASS" : "FAIL",
    };
  }

  // ---- whole pipeline for recorded data ----------------------------------------------------
  function buildRows(data) {
    const seen = new Set();
    const rows = [];
    for (const ticket of data.tickets) {
      const reason = validate(ticket, seen);
      if (reason) {
        rows.push({ id: ticket.id, rejected: reason });
        continue;
      }
      seen.add(ticket.id);
      const lang = detect(ticket.subject + " " + ticket.body, data.words);
      const cls = data.classify[ticket.id];
      const routed = route(cls, data.routing);
      const facts = findFacts({ subject: ticket.subject, body: ticket.body, category: cls.category, language: lang.language, customer_id: ticket.customer_id }, data.records);
      rows.push({
        id: ticket.id,
        subject: ticket.subject,
        body: ticket.body,
        received_at: ticket.received_at,
        language: lang.language,
        confidence: lang.confidence,
        category: cls.category,
        priority: cls.priority,
        customer_id: ticket.customer_id,
        needs_human: cls.needs_human || facts.status === "not_found" || !expectedAnswer({ subject: ticket.subject, body: ticket.body, category: cls.category, language: lang.language, facts: facts }, data.answers),
        facts: facts,
        lookup_status: facts.status,
        reason: cls.reason,
        team: routed ? routed.team : undefined,
        urgent: routed ? routed.urgent : false,
        draft: data.replies[ticket.id],
        answer_used: data.answer_used[ticket.id],
        receipt: data.receipts[ticket.id],
        draft_language: lang.language,
        status: "waiting_for_approval",
      });
    }
    return rows;
  }

  return {
    mulberry32, seededSample, score, detect, validate, classificationProblems, route,
    sentenceCount, bannedHits, internalWords, pickTopic, findFacts, expectedAnswer, answerProblems, groundingProblems, splitSentences, proofSources, receiptRows, receiptProblems, replyProblems, failedChecks, audit, buildRows,
    CHECK_NAMES, STAGE_FOR_CHECK,
  };
});
