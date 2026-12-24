"""Synthetic regressions. Clock times in these fixtures are illustrative, not market data."""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from research.pit import Call, Evidence, Outcome, freeze, is_early_match, next_bar


def at(s):
    return datetime.fromisoformat(s)


BASE = Evidence("origin01", 1, "copy1", at("2024-01-23T09:00+08:00"),
                at("2024-01-23T10:00+08:00"), "One supplier reports a backlog.")
ASOF = at("2024-01-25T16:00+08:00")


def snap(rows, cutoff=ASOF, version="frozen-manifest-01"):
    return freeze(rows, cutoff, version)


class PointInTime(unittest.TestCase):
    def test_wait_for_observation_not_only_publication(self):
        self.assertFalse(snap([BASE], BASE.published_at).rows)
        self.assertEqual(len(snap([BASE], BASE.first_seen_at).rows), 1)

    def test_unknown_or_naive_time_is_not_available(self):
        for t in (None, at("2024-01-20T09:00")):
            with self.subTest(t=t), self.assertRaises(ValueError):
                snap([replace(BASE, first_seen_at=t)])

    def test_timezones_are_normalised(self):
        self.assertEqual(snap([BASE]), snap([replace(BASE,
            published_at=at("2024-01-23T01:00+00:00"))],
            at("2024-01-25T08:00+00:00")))

    def test_revisions_and_mirrors(self):
        correction = replace(BASE, revision=2, witness="copy2", claim="Correction",
            published_at=at("2024-01-26T09:00+08:00"),
            first_seen_at=at("2024-01-26T10:00+08:00"))
        mirror = replace(BASE, witness="later_mirror", first_seen_at=ASOF)
        self.assertEqual(snap([BASE]), snap([correction, mirror, BASE]))
        late = snap([correction, BASE], correction.first_seen_at)
        self.assertEqual(late.blind_input(), ("Correction",))
        self.assertFalse(late.covers([[("origin01", 1)]]))

    def test_conflicting_same_edition_rejected(self):
        with self.assertRaises(ValueError):
            snap([BASE, replace(BASE, claim="contradiction")])

    def test_stable_snapshot_order_and_version(self):
        b = replace(BASE, origin="origin02", witness="copy2", claim="Another observation")
        self.assertEqual(snap([BASE, b]), snap([b, BASE]))
        self.assertNotEqual(snap([BASE]).digest, snap([BASE], version="other").digest)
        self.assertNotEqual(snap([BASE]).digest, snap([b]).digest)

    def test_each_hop_requires_known_evidence(self):
        s = snap([BASE])
        self.assertTrue(s.covers([[("origin01", 1)]]))
        for hops in ([], [[]], [[("origin01", 1)], [("unknown", 1)]]):
            self.assertFalse(s.covers(hops))
        self.assertEqual(s.blind_input(), (BASE.claim,))

    def test_real_calendar_regressions_with_synthetic_clock_times(self):
        # January CPI published February 8; Q2 monetary report published August 9.
        for decision, release in (("2024-01-25", "2024-02-08"),
                                  ("2024-07-10", "2024-08-09")):
            d = at(decision + "T23:59+08:00")
            # End-of-day fixture, not a claim about the true publication minute.
            r = at(release + "T23:59+08:00")
            self.assertFalse(snap([replace(BASE, published_at=r, first_seen_at=r)], d).rows)

    def test_bad_metadata_fails_closed(self):
        for kwargs in ({"witness":""}, {"claim":""}, {"revision":0},
                       {"first_seen_at":at("2024-01-22T08:00+08:00")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                snap([replace(BASE, **kwargs)])


class Evaluator(unittest.TestCase):
    def test_late_signal_never_uses_same_days_earlier_open(self):
        o = at("2024-01-25T09:30+08:00")
        d = at("2024-01-25T11:00+08:00")
        n = at("2024-01-26T09:30+08:00")
        self.assertEqual(next_bar(d, [(n, True), (o, True)]), n)
        self.assertIsNone(next_bar(d, [(o, True)]))

    def test_equal_or_halted_bar_and_latency(self):
        o = at("2024-01-25T09:30+08:00")
        t = timedelta(minutes=1)
        bars = [(o, True), (o+t, False), (o+2*t, True), (o+3*t, True)]
        self.assertEqual(next_bar(o, bars), o+2*t)
        self.assertEqual(next_bar(o, bars, latency=2*t), o+3*t)
        for bad in ([(o, None)], [(o, False), (o, True)]):
            with self.assertRaises(ValueError):
                next_bar(o, bad)

    def test_official_announcement_not_effective_date(self):
        announced = at("2024-01-24T16:00+08:00")
        effective = at("2024-02-05T09:00+08:00")
        outcome = Outcome("rrr", "cut", announced, effective)
        for when in (announced, ASOF):
            self.assertFalse(is_early_match(Call("rrr", "cut", when, effective), outcome))
        self.assertTrue(is_early_match(Call("rrr", "cut", BASE.first_seen_at, effective), outcome))
        self.assertFalse(is_early_match(Call("rrr", "cut", BASE.first_seen_at,
            announced-timedelta(seconds=1)), outcome))

    def test_reverse_repo_is_not_mlf(self):
        d = at("2023-06-12T20:00+08:00")
        first = at("2023-06-13T12:00+08:00")
        second = at("2023-06-15T12:00+08:00")
        c = Call("mlf", "cut", d, first)
        self.assertFalse(is_early_match(c, Outcome("reverse_repo_7d", "cut", first, first)))
        self.assertFalse(is_early_match(c, Outcome("mlf", "cut", second, second)))

    def test_exact_direction_not_a_keyword_or_wildcard(self):
        start = at("2024-01-24T12:00+08:00")
        event = at("2024-01-25T12:00+08:00")
        for actual in ("cut", "raise", "hold"):
            for predicted in ("cut", "raise", "hold"):
                with self.subTest(actual=actual, predicted=predicted):
                    c = Call("rrr", predicted, start, event)
                    o = Outcome("rrr", actual, event, event)
                    self.assertEqual(is_early_match(c, o), predicted == actual)

    def test_uncertain_direction_is_never_scored(self):
        start = at("2024-01-24T12:00+08:00")
        event = at("2024-01-25T12:00+08:00")
        for bad in (None, "", "CUT", "no cut", "cut or hold", "unknown"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    Call("rrr", bad, start, event)
                with self.assertRaises(ValueError):
                    Outcome("rrr", bad, event, event)


if __name__ == "__main__":
    unittest.main()
