# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""
EscrowArbiter - evidence-driven escrow dispute resolution.

A normal escrow arbiter is a single trusted party. This contract replaces that
single point of trust with an explicit two-stage process: independent evidence
sources are fetched and classified inside one strict_eq consensus block, then a
cross-source majority vote against a caller-supplied quorum decides whether the
buyer or the seller prevails. Disagreement is a first-class UNRESOLVED outcome
that preserves the full vote split instead of being silently collapsed.

All case fields, per-source evidence, the vote split and the final release
target are persisted, so every verdict is replayable from state alone.
"""

import json
import genlayer as gl
from genlayer.types import *

ALLOWED_SIDES = ("BUYER", "SELLER", "UNKNOWN")


class EscrowArbiter(gl.contract.Contract):
    case_id: str
    buyer: str
    seller: str
    amount: u256
    quorum: u256
    evidence_urls: str
    evidence: str
    votes: str
    verdict: str
    released_to: str
    cases_total: u256

    def __init__(self):
        self.case_id = ""
        self.buyer = ""
        self.seller = ""
        self.amount = u256(0)
        self.quorum = u256(0)
        self.evidence_urls = "[]"
        self.evidence = "[]"
        self.votes = "{}"
        self.verdict = ""
        self.released_to = ""
        self.cases_total = u256(0)

    @gl.public.write
    def open_case(self, case_id: str, buyer: str, seller: str, amount: u256, evidence_json: str, quorum: u256) -> str:
        urls = json.loads(evidence_json)
        if not isinstance(urls, list) or len(urls) == 0:
            raise Exception("evidence_json must be a non-empty JSON array of URLs")
        if int(amount) <= 0:
            raise Exception("amount must be positive")
        if int(quorum) < 1:
            raise Exception("quorum must be at least 1")
        if int(quorum) > len(urls):
            raise Exception("quorum cannot exceed the number of evidence sources")
        if not case_id.strip() or not buyer.strip() or not seller.strip():
            raise Exception("case_id, buyer and seller must not be empty")

        self.case_id = case_id
        self.buyer = buyer
        self.seller = seller
        self.amount = amount
        self.quorum = quorum
        self.evidence_urls = json.dumps(urls, sort_keys=True)
        self.evidence = "[]"
        self.votes = "{}"
        self.verdict = ""
        self.released_to = ""
        self.cases_total = u256(int(self.cases_total) + 1)
        return "OPEN"

    @gl.public.write
    def adjudicate(self, question: str) -> str:
        urls = json.loads(self.evidence_urls)
        if len(urls) == 0:
            raise Exception("no case has been opened")
        if not question.strip():
            raise Exception("question must not be empty")
        quorum = int(self.quorum)

        def collect() -> str:
            result = []
            for source_url in urls:
                url = str(source_url)
                try:
                    page_text = str(gl.nondet.web.request(url))[:6000]
                    task = (
                        "You are a strict escrow dispute evidence examiner.\n"
                        "DISPUTE QUESTION: " + question + "\n"
                        "EVIDENCE FROM " + url + ":\n" + page_text + "\n\n"
                        "Decide whether the evidence supports the BUYER or the SELLER.\n"
                        "Rules:\n"
                        '- "BUYER" only if the evidence explicitly supports the buyer claim.\n'
                        '- "SELLER" only if the evidence explicitly supports the seller claim.\n'
                        '- "UNKNOWN" if the evidence is silent, ambiguous, or does not resolve the dispute.\n\n'
                        'Respond with JSON only, no prose and no markdown:\n'
                        '{"verdict": "BUYER" | "SELLER" | "UNKNOWN", "quote": "supporting excerpt, max 200 chars"}'
                    )
                    raw = str(gl.nondet.exec_prompt(task)).strip()
                    start = raw.find("{")
                    end = raw.rfind("}")
                    if start >= 0 and end > start:
                        raw = raw[start:end + 1]
                    parsed = json.loads(raw)
                    side = str(parsed.get("verdict", "UNKNOWN")).strip().upper()
                    quote = str(parsed.get("quote", ""))[:200]
                except Exception as error:
                    side = "UNKNOWN"
                    quote = ("source unusable: " + str(error))[:200]

                if side not in ALLOWED_SIDES:
                    side = "UNKNOWN"

                result.append({"url": url, "verdict": side, "quote": quote})

            return json.dumps(result, sort_keys=True)

        payload = gl.eq_principle.strict_eq(collect)
        evidence = json.loads(payload if isinstance(payload, str) else str(payload))

        buyer_votes = 0
        seller_votes = 0
        unknown_votes = 0
        for item in evidence:
            if item["verdict"] == "BUYER":
                buyer_votes = buyer_votes + 1
            elif item["verdict"] == "SELLER":
                seller_votes = seller_votes + 1
            else:
                unknown_votes = unknown_votes + 1

        self.evidence = json.dumps(evidence, sort_keys=True)
        self.votes = json.dumps(
            {"BUYER": buyer_votes, "SELLER": seller_votes, "UNKNOWN": unknown_votes},
            sort_keys=True,
        )

        if buyer_votes >= quorum and buyer_votes > seller_votes:
            self.verdict = "BUYER"
            self.released_to = self.buyer
        elif seller_votes >= quorum and seller_votes > buyer_votes:
            self.verdict = "SELLER"
            self.released_to = self.seller
        else:
            self.verdict = "UNRESOLVED"
            self.released_to = ""

        return self.verdict

    @gl.public.view
    def get_case(self) -> dict:
        return {
            "case_id": self.case_id,
            "buyer": self.buyer,
            "seller": self.seller,
            "amount": int(self.amount),
            "quorum": int(self.quorum),
            "verdict": self.verdict,
            "released_to": self.released_to,
        }

    @gl.public.view
    def get_evidence(self) -> dict:
        return {
            "votes": json.loads(self.votes),
            "evidence": json.loads(self.evidence),
        }

    @gl.public.view
    def stats(self) -> dict:
        return {"cases_opened": int(self.cases_total)}
