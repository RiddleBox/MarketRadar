"""Offline research primitives. No database, model calls, market feed, or trades."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

PROTOCOL = "market-radar/pit-v2"


def utc(t):
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("an explicit timezone-aware timestamp is required")
    return t.astimezone(timezone.utc)


def text(x):
    if not isinstance(x, str) or not x.strip():
        raise ValueError("a non-empty string is required")
    return x


@dataclass(frozen=True)
class Evidence:
    # origin identifies one originating story/filing, not the whole publisher.
    origin: str
    revision: int
    witness: str  # immutable copy/archive locator; never shown to the model
    published_at: datetime  # when THIS edition became public
    first_seen_at: datetime  # when this exact copy was observable by the pipeline
    claim: str  # canonical content for this origin + revision, not an outcome label


@dataclass(frozen=True)
class Snapshot:
    as_of: datetime
    data_version: str  # pinned upstream manifest, NOT a mutable branch name
    rows: tuple[Evidence, ...]
    digest: str

    def blind_input(self):
        # Do not expose archive paths, record names, expected outcomes or the ledger.
        return tuple(r.claim for r in self.rows)

    def covers(self, hops):
        """hops = iterable of iterables of (origin, revision). Every hop needs
        at least one reference; every cited edition must be in this snapshot.
        This checks temporal support, NOT causality or truth.
        """
        ledger = {(r.origin, r.revision) for r in self.rows}
        groups = [set(group) for group in hops]
        return bool(groups) and all(g and g <= ledger for g in groups)


def freeze(rows, as_of, data_version):
    """Build a reproducible as-of view from caller-supplied immutable records.

    Unknown clocks raise (quarantine input, never invent a date). Later copies
    are excluded; event/effective dates cannot grant availability. A wire story
    and its syndicated copies count once. Revisions are positive origin-local
    integers; version identifiers or contents cannot substitute for timestamps.
    """
    cutoff, version = utc(as_of), text(data_version)
    editions = {}
    for r in rows:
        pub, seen = utc(r.published_at), utc(r.first_seen_at)
        if max(pub, seen) > cutoff:
            continue
        origin, witness, claim = text(r.origin), text(r.witness), text(r.claim)
        if type(r.revision) is not int or r.revision < 1 or seen < pub:
            raise ValueError("invalid published/observed edition")
        canon = Evidence(origin, r.revision, witness, pub, seen, claim)
        key = (origin, r.revision)
        old = editions.get(key)
        if old and (old.claim != claim or old.published_at != pub):
            raise ValueError("conflicting canonical edition; quarantine the corpus")
        if old is None or (seen, witness) < (old.first_seen_at, old.witness):
            editions[key] = canon
    latest = {}
    for k in sorted(editions):
        latest[k[0]] = editions[k]
    chosen = tuple(latest.values())
    serial = [PROTOCOL, version, cutoff.isoformat(), [
        [r.origin, r.revision, r.witness, r.published_at.isoformat(),
         r.first_seen_at.isoformat(), r.claim] for r in chosen]]
    signature = sha256(json.dumps(serial, ensure_ascii=False, separators=(",", ":"))
                       .encode("utf-8")).hexdigest()
    return Snapshot(cutoff, version, chosen, signature)


def next_bar(decision_at, opens, latency=timedelta(0)):
    """Synthetic single-instrument fixture. (open_at, executable) pairs supplied
    by caller; strict > ready time, including ties. Not a price or order fill.
    """
    if latency < timedelta(0):
        raise ValueError("negative latency")
    ready = utc(decision_at) + latency
    bars = {}
    for at, tradable in opens:
        t = utc(at)
        if type(tradable) is not bool or (t in bars and bars[t] != tradable):
            raise ValueError("unknown or inconsistent bar eligibility")
        bars[t] = tradable
    return min((t for t, ok in bars.items() if ok and t > ready), default=None)


def direction(value):
    """A normalized policy direction; no keyword matching or implicit defaults."""
    if not isinstance(value, str) or value not in ("cut", "raise", "hold"):
        raise ValueError("direction must be explicitly cut, raise, or hold")
    return value


@dataclass(frozen=True)
class Call:
    """Frozen BEFORE scoring; instrument is a normalized taxonomy key."""
    instrument: str
    direction: str
    made_at: datetime
    expires_at: datetime

    def __post_init__(self):
        direction(self.direction)


@dataclass(frozen=True)
class Outcome:
    """Evaluator-only ledger. First public announcement is not effective date.

    A hold must itself be officially announced; no announcement is not a hold.
    """
    instrument: str
    direction: str
    announced_at: datetime
    effective_at: datetime

    def __post_init__(self):
        direction(self.direction)


def is_early_match(call, outcome):
    """Exact instrument AND direction, then one predeclared announcement horizon.

    This evaluates one case, not statistical prediction accuracy.
    """
    start, end = utc(call.made_at), utc(call.expires_at)
    announced, effective = utc(outcome.announced_at), utc(outcome.effective_at)
    predicted, actual = direction(call.direction), direction(outcome.direction)
    if start >= end or announced > effective:
        raise ValueError("invalid horizon or inapplicable announcement target")
    return (text(call.instrument) == text(outcome.instrument)
            and predicted == actual and start < announced <= end)
