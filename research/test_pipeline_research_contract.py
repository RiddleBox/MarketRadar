import json
from datetime import datetime, timedelta, timezone
import unittest

from core.schemas import Direction
from research.pit import Evidence, freeze
from research.pipeline_research_contract import evaluate_reply, with_posterior

NOW = datetime(2025, 1, 2, tzinfo=timezone.utc)


class FixtureClient:
    """In-memory JSON fixture, not a client for any API."""
    def __init__(self, records):
        self.raw = json.dumps(records)

    def response(self):
        return self.raw


class FixtureJudge:
    """Counts research candidates only; no decision, market or position logic."""
    def judge(self, candidates):
        return tuple((c.lineage_id, c.direction.value) for c in candidates)


class CandidateContractTests(unittest.TestCase):
    def setUp(self):
        self.src = Evidence("fixture-origin", 1, "fixture-archive/1",
                            NOW - timedelta(hours=2), NOW - timedelta(hours=1),
                            "Synthetic component delay.")
        duplicate = Evidence(self.src.origin, 1, "fixture-syndicated/1",
                             self.src.published_at, NOW, self.src.claim)
        future = Evidence(self.src.origin, 2, "fixture-archive/2",
                          NOW + timedelta(hours=1), NOW + timedelta(hours=2),
                          "Future synthetic claim.")
        self.snapshot = freeze([self.src, duplicate, future], NOW, "fixture-manifest-1")

    def row(self):
        return {"instrument": "fixture-component", "description": "Synthetic research only",
                "direction": "BEARISH", "chain": [
                    {"cause": "delay", "effect": "shortage", "relation": "supply_constrains",
                     "confidence": 0.8, "reasoning": "Fixture hypothesized relation",
                     "refs": [["fixture-origin", 1]]}]}

    def evaluate(self, rows):
        reply = FixtureClient({"candidates": rows}).response()
        return evaluate_reply(self.snapshot, reply)

    def test_missing_chain_or_citation_fails(self):
        row = self.row()
        row["chain"] = []
        self.assertEqual(self.evaluate([row]).status, "failed")
        row = self.row()
        row["chain"][0]["refs"] = []
        self.assertEqual(self.evaluate([row]).status, "failed")
        row["chain"][0]["refs"] = [["fixture-origin", 2]]
        self.assertEqual(self.evaluate([row]).status, "failed")

    def test_ambiguous_direction_not_default_bullish(self):
        row = self.row()
        del row["direction"]
        self.assertEqual(self.evaluate([row]).status, "failed")
        row["direction"] = "bullish or bearish"
        self.assertEqual(self.evaluate([row]).status, "failed")
        row["direction"] = "UNCERTAIN"
        result = self.evaluate([row])
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.candidates[0].direction, Direction.UNCERTAIN)

    def test_duplicate_source_lineage_and_conflict(self):
        row = self.row()
        duplicate = self.row()
        duplicate["chain"][0]["refs"] *= 2
        result = self.evaluate([row, duplicate])
        self.assertEqual(result.status, "ready")
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].evidence, (self.src,))
        duplicate["direction"] = "BULLISH"
        self.assertEqual(self.evaluate([row, duplicate]).status, "failed")

    def test_empty_ready_failed_and_fixture_judge(self):
        self.assertEqual(self.evaluate([]).status, "empty")
        self.assertEqual(evaluate_reply(self.snapshot, "not-json").status, "failed")
        self.assertEqual(evaluate_reply(self.snapshot, "{}").status, "failed")
        ready = self.evaluate([self.row()])
        self.assertEqual(ready.status, "ready")
        self.assertEqual(FixtureJudge().judge(ready.candidates),
                         ((ready.candidates[0].lineage_id, "BEARISH"),))
        self.assertEqual(self.evaluate([self.row(), {}]).status, "failed")

    def test_retains_exact_source_chain_time_and_separate_prior(self):
        candidate = self.evaluate([self.row()]).candidates[0]
        self.assertEqual(candidate.evidence, (self.src,))
        self.assertEqual(candidate.chain[0].refs, (("fixture-origin", 1),))
        self.assertEqual(candidate.chain[0].reasoning, "Fixture hypothesized relation")
        self.assertEqual(candidate.as_of, NOW)
        self.assertEqual(candidate.known_at, self.src.first_seen_at)
        self.assertEqual(candidate.snapshot_digest, self.snapshot.digest)
        self.assertAlmostEqual(candidate.prior, 0.8)
        self.assertIsNone(candidate.posterior)
        revised = with_posterior(candidate, 0.35, "fixture-calibration", NOW)
        self.assertEqual(revised.prior, candidate.prior)
        self.assertEqual(revised.posterior, 0.35)
        self.assertEqual(revised.calibration_known_at, NOW)
        self.assertEqual(revised.calibration_ref, "fixture-calibration")
        self.assertEqual(revised.evidence, candidate.evidence)
        with self.assertRaises(ValueError):
            with_posterior(candidate, 0.35, "future", NOW + timedelta(seconds=1))
        row = self.row()
        row["posterior"] = 0.35
        self.assertEqual(self.evaluate([row]).status, "failed")


    def _path(self, pairs):
        row = self.row()
        first = row["chain"][0]
        row["chain"] = [dict(first, cause=cause, effect=effect) for cause, effect in pairs]
        return row

    def test_matched_connected_and_disconnected_same_evidence(self):
        connected = self._path([("A", "B"), ("B", "C")])
        disconnected = self._path([("A", "B"), ("X", "C")])
        accepted = self.evaluate([connected])
        rejected = self.evaluate([disconnected])
        self.assertEqual(accepted.status, "ready")
        self.assertEqual(rejected.status, "failed")
        self.assertIn("disconnected", rejected.reason)
        self.assertEqual(accepted.candidates[0].chain_structure, "ordered_simple_path")
        self.assertEqual(accepted.candidates[0].causal_support, "unreviewed")
        self.assertEqual(accepted.candidates[0].evidence, (self.src,))

    def test_reordered_hops_not_auto_repaired(self):
        result = self.evaluate([self._path([("B", "C"), ("A", "B")])])
        self.assertEqual(result.status, "failed")
        self.assertIn("misordered", result.reason)

    def test_cycle_rejected(self):
        result = self.evaluate([self._path([("A", "B"), ("B", "A")])])
        self.assertEqual(result.status, "failed")
        self.assertIn("cycle", result.reason)

    def test_self_loop_rejected(self):
        result = self.evaluate([self._path([("A", "A")])])
        self.assertEqual(result.status, "failed")
        self.assertIn("self-loop", result.reason)

    def test_branching_is_not_an_ordered_path(self):
        result = self.evaluate([self._path([("A", "B"), ("A", "C")])])
        self.assertEqual(result.status, "failed")
        self.assertIn("disconnected", result.reason)

if __name__ == "__main__":
    unittest.main()
