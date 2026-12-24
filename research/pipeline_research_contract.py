"""Candidate contract for OFFLINE fixtures only. No pipeline or API integration.

Input: a frozen research.pit snapshot and explicit JSON produced elsewhere.
Output: research candidates, not MarketSignal, trade signals or orders.
Evidence citation checks establish availability, not causal correctness.
V2: validates an ordered simple path (not a graph), strict exact node IDs.
READY means shape + PIT membership only, not independent causal support.
For prospective research, freeze the forecast and its actual issuance timestamp
before observing a separately sourced operational outcome. as_of is the evidence
cutoff, NOT proof of issuance. Never infer outcome or timing from a later price move.
"""
from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
import json
import math

from core.schemas import Direction
from research.pit import Evidence, Snapshot, freeze, text, utc


@dataclass(frozen=True)
class Hop:
    cause: str
    effect: str
    relation: str
    confidence: float
    reasoning: str
    refs: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Candidate:
    lineage_id: str
    instrument: str  # synthetic identifier in all tests; no market lookup
    description: str
    direction: Direction
    chain: tuple[Hop, ...]
    evidence: tuple[Evidence, ...]
    as_of: datetime
    known_at: datetime  # latest observation of a cited edition; not event_time
    data_version: str
    snapshot_digest: str
    prior: float
    chain_structure: str  # ordered_simple_path
    causal_support: str  # unreviewed (no semantic verification here)
    posterior: float | None = None
    calibration_ref: str | None = None
    calibration_known_at: datetime | None = None


@dataclass(frozen=True)
class Result:
    status: str  # failed | empty | ready
    candidates: tuple[Candidate, ...] = ()
    reason: str | None = None


def probability(value):
    if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("invalid confidence")
    return float(value)


def _hop(row):
    refs = set()
    for ref in row["refs"]:
        if not isinstance(ref, list) or len(ref) != 2 or type(ref[1]) is not int or ref[1] < 1:
            raise ValueError("invalid edition reference")
        refs.add((text(ref[0]), ref[1]))
    return Hop(text(row["cause"]), text(row["effect"]), text(row["relation"]),
               probability(row["confidence"]), text(row["reasoning"]), tuple(sorted(refs)))


def _require_ordered_simple_path(chain):
    """Exact node IDs, ordered list. No auto-reordering, branching or cycles.

    Semantic entity resolution and graph-wide inference require a different
    contract; this deliberately narrow check cannot prove that a relation holds.
    """
    if not chain:
        raise ValueError("missing causal chain")
    seen = {chain[0].cause}
    tail = chain[0].cause
    for hop in chain:
        if hop.cause != hop.cause.strip() or hop.effect != hop.effect.strip():
            raise ValueError("node IDs must be canonical exact strings")
        if hop.cause != tail:
            raise ValueError("disconnected or misordered causal path")
        if hop.effect in seen:
            raise ValueError("cycle or self-loop in causal path")
        seen.add(hop.effect)
        tail = hop.effect


def _convert(snapshot, row):
    if "posterior" in row:
        raise ValueError("posterior requires separate calibration provenance")
    instrument = text(row["instrument"])
    direction = Direction(row["direction"])  # UNCERTAIN valid; never assume BULLISH
    chain = tuple(_hop(r) for r in row["chain"])
    hop_keys = {(h.cause, h.effect, h.relation, h.refs) for h in chain}
    if len(hop_keys) != len(chain):
        raise ValueError("duplicate causal hop")
    _require_ordered_simple_path(chain)
    if not snapshot.covers(h.refs for h in chain):
        raise ValueError("missing or unavailable causal-chain evidence")
    # Deduplicate repeated citations. A causal graph is NOT validated by this check.
    references = {ref for hop in chain for ref in hop.refs}
    evidence = tuple(r for r in snapshot.rows if (r.origin, r.revision) in references)
    identity = [snapshot.digest, instrument,
                [[h.cause, h.effect, h.relation, h.refs] for h in chain]]
    lineage_id = sha256(json.dumps(identity, separators=(",", ":")).encode("utf-8")).hexdigest()
    prior = (math.exp(sum(math.log(h.confidence) for h in chain) / len(chain))
             if all(h.confidence > 0 for h in chain) else 0.0)
    return Candidate(lineage_id, instrument, text(row["description"]), direction,
                     chain, evidence, snapshot.as_of, max(r.first_seen_at for r in evidence),
                     snapshot.data_version, snapshot.digest, prior,
                     chain_structure="ordered_simple_path", causal_support="unreviewed")


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def evaluate_reply(snapshot: Snapshot, reply_json: str) -> Result:
    """A malformed/non-evidenced batch fails closed rather than appearing empty."""
    try:
        # Guard against caller constructing Snapshot directly with altered rows.
        if freeze(snapshot.rows, snapshot.as_of, snapshot.data_version) != snapshot:
            raise ValueError("snapshot mismatch")
        reply = json.loads(reply_json, object_pairs_hook=_unique_fields)
        if not isinstance(reply, dict) or not isinstance(reply.get("candidates"), list):
            raise ValueError("missing candidates list")
        candidates = {}
        for row in reply["candidates"]:
            candidate = _convert(snapshot, row)
            existing = candidates.get(candidate.lineage_id)
            if existing is not None and existing != candidate:
                raise ValueError("conflicting duplicate lineage")
            candidates[candidate.lineage_id] = candidate
        return Result("ready" if candidates else "empty", tuple(candidates.values()))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        return Result("failed", reason=f"{type(exc).__name__}: {exc}")


def with_posterior(candidate: Candidate, score, witness, known_at) -> Candidate:
    """Attach caller-supplied calibration only. This does NOT prove calibration
    validity or independence; the witness must be verified in a separate review.
    """
    when = utc(known_at)
    if when > candidate.as_of:
        raise ValueError("calibration evidence postdates the decision")
    return replace(candidate, posterior=probability(score), calibration_ref=text(witness),
                   calibration_known_at=when)
