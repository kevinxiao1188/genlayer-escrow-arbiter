# EscrowArbiter — GenLayer Intelligent Contract

A dispute-resolution primitive for escrow payments on GenLayer. Instead of
trusting a single arbiter, this contract distributes the decision across
independent evidence sources and a caller-supplied quorum. Disagreement is an
explicit, recorded outcome rather than a silently collapsed verdict.

Written against the current contract SDK (`# v0.4.0`, `import genlayer as gl`,
`gl.contract.Contract`) and deployed in GenLayer Studio.

## Why it is not a thin LLM wrapper

Two consensus layers are applied explicitly:

| Layer | Mechanism | What it prevents |
| --- | --- | --- |
| Per source | One canonical JSON payload per source, produced inside a single `gl.eq_principle.strict_eq` block | Hallucinated, drifting or partially parsed extractions - every validator re-fetches and must reproduce the same canonical JSON |
| Cross source | Majority vote over per-source verdicts against a caller-supplied quorum | A single compromised or misleading source capturing the payout - disagreement is recorded as `UNRESOLVED`, never collapsed |

Each source is fetched with `gl.nondet.web.request(url)` and classified with
`gl.nondet.exec_prompt(...)`, both inside the same non-deterministic block. A
source that errors out degrades to `UNKNOWN` with a reason instead of aborting
the whole case, so one dead URL cannot block a quorum.

Model output is normalised before it can affect state: `verdict` is upper-cased
and clipped to `BUYER` / `SELLER` / `UNKNOWN`, `quote` is truncated to 200 chars,
and the pair is serialised with `sort_keys=True`.

## State

Flat, replayable fields - no nested storage objects:

| Field | Purpose |
| --- | --- |
| `case_id`, `buyer`, `seller`, `amount` | Escrow case identity and value |
| `quorum` | Number of agreeing sources required to release |
| `evidence_urls` | Source set used for the last adjudication |
| `evidence`, `votes` | Per-source verdict + quote and the full vote split as JSON |
| `verdict`, `released_to` | Outcome (`BUYER` / `SELLER` / `UNRESOLVED`) and payout target |
| `cases_total` | Number of cases opened (`u256`) |

Every adjudication is replayable from state alone: case, source set, quorum,
per-source evidence, vote split and payout target are all persisted.

## API

| Method | Type | Description |
| --- | --- | --- |
| `open_case(case_id, buyer, seller, amount, evidence_json, quorum)` | write | Open a case with a non-empty JSON array of source URLs and a valid quorum |
| `adjudicate(question)` | write | Run one consensus round, store evidence + votes, return the verdict |
| `get_case()` | view | Case identity, amount, quorum, verdict and payout target |
| `get_evidence()` | view | Vote split and per-source evidence |
| `stats()` | view | Number of cases opened |

Because the view methods are non-mutating, downstream contracts can consume
this arbiter as a reusable component.

## Reproduce

1. Open GenLayer Studio: <https://studio.genlayer.com/>
2. Create a contract file and paste `escrow_arbiter.py`
3. Run and Debug -> **Deploy** (no constructor arguments)
4. `open_case` with a JSON array of evidence URLs and a quorum
5. `adjudicate` with the dispute question, then read `get_case` and `get_evidence`

## Notes

- Keep the `Depends` header on line 1 - it pins the GenVM SDK hash.
- Non-deterministic calls (`gl.nondet.*`) must stay inside the consensus closure;
  storage writes happen only after the agreed value comes back.
- `u256` is the only integer storage type: `self.cases_total = u256(int(self.cases_total) + 1)`.
- `print()` output does not go through consensus; it is for debugging only.
