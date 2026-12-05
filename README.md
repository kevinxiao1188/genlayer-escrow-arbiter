# CorroboratedFactOracle — GenLayer Intelligent Contract

A fact-resolution primitive for GenLayer that only settles a claim when several
independent sources agree. Single-source oracles are a single point of failure;
this contract makes disagreement an explicit, recorded outcome instead of
silently trusting one page and one LLM call.

Written against the current contract SDK (`# v0.4.0`, `import genlayer as gl`,
`gl.contract.Contract`) and deployed in GenLayer Studio.

## Consensus design

Two explicit layers:

| Layer | Mechanism | What it prevents |
| --- | --- | --- |
| Per source | One canonical JSON payload per source, produced inside a single `gl.eq_principle.strict_eq` block | Drifting, hallucinated or partially parsed extractions — every validator re-fetches and must reproduce the same canonical JSON |
| Cross source | Majority vote over per-source verdicts against a caller-supplied quorum | Single-source capture and premature resolution — disagreement is recorded as `UNRESOLVED`, never collapsed |

Each source is fetched with `gl.nondet.web.request(url)` and classified with
`gl.nondet.exec_prompt(...)`, both inside the same non-deterministic block. A
source that errors out is recorded as `UNKNOWN` with the failure reason rather
than aborting the whole resolution, so one dead URL cannot block a quorum.

Model output is normalised before it can affect state: `verdict` is upper-cased
and clipped to `YES` / `NO` / `UNKNOWN`, `quote` is truncated to 200 chars, and
the pair is serialised with `sort_keys=True`. Anything outside that envelope
degrades to `UNKNOWN`.

## State

Flat, replayable fields — no nested storage objects:

| Field | Purpose |
| --- | --- |
| `last_claim` | The proposition that was resolved |
| `last_threshold` | Required quorum (`u256`) |
| `last_votes` | Full vote split as JSON |
| `last_evidence` | Per-source verdict + supporting quote as JSON |
| `last_verdict` | Outcome (`YES` / `NO` / `UNRESOLVED`) |
| `resolved_total` / `unresolved_total` | Counters (`u256`) |

Every resolution is replayable from state alone: claim, quorum, per-source
evidence and the final verdict are all persisted, so a reviewer can re-derive
how the verdict was reached without trusting an off-chain log.

## API

| Method | Type | Description |
| --- | --- | --- |
| `resolve(claim, sources_json, threshold)` | write | Runs one consensus round over all sources, stores votes + evidence, returns the verdict |
| `get_last()` | view | Last resolved claim with its votes and per-source evidence |
| `claim_holds()` | view | Convenience predicate for downstream contracts |
| `stats()` | view | Counters of resolved / unresolved attempts |

Because `claim_holds` is a view, other contracts can consume this oracle as a
reusable component instead of re-implementing extraction consensus.

## Reproduce

1. Open GenLayer Studio: <https://studio.genlayer.com/>
2. Create a contract file and paste `corroborated_fact_oracle.py`
3. Run and Debug → **Deploy** (no constructor arguments)
4. `resolve` with `claim`, `sources_json` (JSON array of URLs) and `threshold`
5. Read `get_last` to inspect votes and evidence

## Notes

- Keep the `Depends` header on line 1 — it pins the GenVM SDK hash.
- Non-deterministic calls (`gl.nondet.*`) must stay inside the consensus closure;
  storage writes happen only after the agreed value comes back.
- `u256` is the only integer storage type: `self.resolved_total = u256(int(x) + 1)`.
- `print()` output does not go through consensus; it is for debugging only.
