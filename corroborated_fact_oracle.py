# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""
CorroboratedFactOracle - a multi-source fact-resolution primitive.

A fact oracle that trusts one page and one LLM call is a single point of
failure. This contract resolves a claim against several independent sources and
only declares it RESOLVED when a quorum of sources agrees.

Consensus has two explicit layers:
1. Per source: the extraction is normalised into canonical JSON so drifting or
   partially-parsed extractions cannot pass silently.
2. Cross source: majority vote over the per-source verdicts against a
   caller-supplied quorum. Disagreement is a first-class outcome, recorded as
   UNRESOLVED with the full split preserved - never silently collapsed.

Every resolution is replayable from state alone: claim, source set, quorum,
per-source evidence and the final verdict are all persisted.
"""

import json
import genlayer as gl
from genlayer.types import *

ALLOWED_VERDICTS = ("YES", "NO", "UNKNOWN")


class CorroboratedFactOracle(gl.contract.Contract):
    last_claim: str
    last_verdict: str
    last_votes: str
    last_evidence: str
    last_threshold: u256
    resolved_total: u256
    unresolved_total: u256

    def __init__(self):
        self.last_claim = ""
        self.last_verdict = ""
        self.last_votes = "{}"
        self.last_evidence = "[]"
        self.last_threshold = u256(0)
        self.resolved_total = u256(0)
        self.unresolved_total = u256(0)

    @gl.public.write
    def resolve(self, claim: str, sources_json: str, threshold: u256) -> str:
        sources = json.loads(sources_json)
        if not isinstance(sources, list) or len(sources) == 0:
            raise Exception("sources_json must be a non-empty JSON array of URLs")
        if int(threshold) < 1:
            raise Exception("threshold must be at least 1")
        if int(threshold) > len(sources):
            raise Exception("threshold cannot exceed the number of sources")
        if not claim.strip():
            raise Exception("claim must not be empty")

        def extract_all() -> str:
            evidence = []
            for source_url in sources:
                url = str(source_url)
                try:
                    page_text = str(gl.nondet.web.request(url))[:6000]
                    task = (
                        "You are a strict fact-checking extractor.\n"
                        "CLAIM: " + claim + "\n"
                        "SOURCE CONTENT:\n" + page_text + "\n\n"
                        "Decide whether the source content supports the claim.\n"
                        "Rules:\n"
                        '- "YES" only if the source explicitly supports the claim.\n'
                        '- "NO" only if the source explicitly contradicts the claim.\n'
                        '- "UNKNOWN" if the source is silent, ambiguous, or does not resolve the claim.\n\n'
                        'Respond with JSON only, no prose and no markdown:\n'
                        '{"verdict": "YES" | "NO" | "UNKNOWN", "quote": "supporting excerpt, max 200 chars"}'
                    )
                    raw = str(gl.nondet.exec_prompt(task)).strip()
                    start = raw.find("{")
                    end = raw.rfind("}")
                    if start >= 0 and end > start:
                        raw = raw[start:end + 1]
                    parsed = json.loads(raw)
                    verdict = str(parsed.get("verdict", "UNKNOWN")).strip().upper()
                    quote = str(parsed.get("quote", ""))[:200]
                except Exception as error:
                    verdict = "UNKNOWN"
                    quote = ("source unusable: " + str(error))[:200]

                if verdict not in ALLOWED_VERDICTS:
                    verdict = "UNKNOWN"

                evidence.append({"url": url, "verdict": verdict, "quote": quote})

            return json.dumps(evidence, sort_keys=True)

        payload = gl.eq_principle.strict_eq(extract_all)
        evidence = json.loads(payload if isinstance(payload, str) else str(payload))

        yes_votes = 0
        no_votes = 0
        unknown_votes = 0
        for item in evidence:
            if item["verdict"] == "YES":
                yes_votes = yes_votes + 1
            elif item["verdict"] == "NO":
                no_votes = no_votes + 1
            else:
                unknown_votes = unknown_votes + 1

        quorum = int(threshold)
        decided = (yes_votes >= quorum and yes_votes > no_votes) or (
            no_votes >= quorum and no_votes > yes_votes
        )

        self.last_claim = claim
        self.last_threshold = threshold
        self.last_evidence = json.dumps(evidence, sort_keys=True)
        self.last_votes = json.dumps(
            {"YES": yes_votes, "NO": no_votes, "UNKNOWN": unknown_votes}, sort_keys=True
        )

        if decided:
            self.last_verdict = "YES" if yes_votes > no_votes else "NO"
            self.resolved_total = u256(int(self.resolved_total) + 1)
        else:
            self.last_verdict = "UNRESOLVED"
            self.unresolved_total = u256(int(self.unresolved_total) + 1)

        return self.last_verdict

    @gl.public.view
    def get_last(self) -> dict:
        return {
            "claim": self.last_claim,
            "threshold": int(self.last_threshold),
            "verdict": self.last_verdict,
            "votes": json.loads(self.last_votes),
            "evidence": json.loads(self.last_evidence),
        }

    @gl.public.view
    def claim_holds(self) -> bool:
        return self.last_verdict == "YES"

    @gl.public.view
    def stats(self) -> dict:
        return {
            "resolved": int(self.resolved_total),
            "unresolved_attempts": int(self.unresolved_total),
        }
