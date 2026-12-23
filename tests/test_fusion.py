"""Properties of the evidence-based fusion (ADR 0011). Each one was false for the formula it replaced."""
import datetime as dt
import importlib.util
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("fusion_under_test", ROOT / "platform/retrieval/fusion.py")
fusion = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = fusion
_spec.loader.exec_module(fusion)
Channel, fuse = fusion.Channel, fusion.fuse

T0 = dt.datetime(2026, 12, 22, 9, 0, tzinfo=dt.timezone.utc)     # the index was refreshed here
OLD = T0 - dt.timedelta(days=30)
K, DEPTH = 60, 50


def after(**kw):
    return T0 + dt.timedelta(**kw)


def run(sql, ann, facts, *, policy="freshness_weighted", sql_proof=after(minutes=1), ann_proof=T0, limit=10,
        kind="exponential", alpha=1.0, beta=1.0, live=None):
    return fuse(Channel([(key, None) for key in sql], sql_proof, 300, alpha),
                Channel([(key, T0) for key in ann], ann_proof, 1800, beta), facts,
                policy=policy, k=K, depth=DEPTH, limit=limit, kind=kind, live=live)


def keys(hits):
    return [hit["key"] for hit in hits]


class EvidenceFusion(unittest.TestCase):
    def pools(self, n=300):
        rng = random.Random(4)
        for _ in range(n):
            ids = list(range(200))
            dead = set(rng.sample(ids, 20))
            ann = rng.sample(ids, DEPTH)
            dead.add(ann[0])
            sql = rng.sample([i for i in ids if i not in dead], DEPTH)
            yield sql, ann, dead

    def test_nothing_changed_means_plain_rrf_however_old_the_index_is(self):
        for sql, ann, _ in self.pools():
            facts = {key: (True, OLD, False) for key in range(200)}
            for proof in (after(seconds=1), after(hours=1), after(days=400)):
                for kind in ("exponential", "linear", "step"):
                    self.assertEqual(keys(run(sql, ann, facts, sql_proof=proof, kind=kind)),
                                     keys(run(sql, ann, None, policy="rrf")))

    def test_an_entity_gold_calls_ineligible_never_returns_at_any_age(self):
        for sql, ann, dead in self.pools():
            facts = {key: (key not in dead, after(seconds=30) if key in dead else OLD, False) for key in range(200)}
            for proof in (after(minutes=1), after(minutes=6), after(days=16)):
                got = keys(run(sql, ann, facts, sql_proof=proof))
                self.assertFalse(dead & set(got))
                self.assertEqual(len(got), 10)

    def test_staleness_alone_never_empties_an_answer(self):
        facts = {1: (True, after(days=399), True)}
        for kind in ("exponential", "linear", "step"):
            for sql_proof, ann_proof in ((after(days=400), T0), (None, T0), (after(days=400), None), (None, None)):
                self.assertEqual(keys(run([], [1], facts, sql_proof=sql_proof, ann_proof=ann_proof, kind=kind)), [1])

    def test_without_any_proof_the_channels_are_equal_but_newer_rows_still_count(self):
        facts = {1: (False, after(seconds=5), False), 2: (True, OLD, False), 3: (False, OLD, False)}
        hits = run([2], [1, 2, 3], facts, sql_proof=None, ann_proof=None)
        self.assertEqual(keys(hits), [2, 3])            # 1 is refuted by its own newer row, 3 cannot be checked
        by_key = {hit["key"]: hit["channels"] for hit in hits}
        self.assertEqual(by_key[2]["sql"]["weight"], 1.0)
        self.assertEqual(by_key[3]["ann"]["evidence"], "unchecked")

    def test_a_missing_gold_row_is_refuted_only_by_a_fresher_gold(self):
        self.assertEqual(run([], [7], {}), [])
        self.assertEqual(keys(run([], [7], {}, sql_proof=None)), [7])

    def test_only_a_different_text_is_attenuated_and_always_by_the_floor(self):
        floor = fusion.rank_floor(K, DEPTH)
        for gap in (dt.timedelta(seconds=1), dt.timedelta(days=9)):
            for proofs in ({}, {"sql_proof": None, "ann_proof": None}):
                for content_changed, evidence, weight in ((True, "changed", floor), (False, "confirmed", 1.0)):
                    hit, = run([], [1], {1: (True, T0 + gap, content_changed)}, **proofs)
                    self.assertEqual(hit["channels"]["ann"]["evidence"], evidence)
                    self.assertAlmostEqual(hit["channels"]["ann"]["weight"], weight)
        self.assertAlmostEqual(floor / (K + 1), 1 / (K + DEPTH))    # first place, floored, equals last place

    def test_an_ineligible_entity_is_refuted_whatever_its_text_says(self):
        for content_changed in (True, False, None):
            self.assertEqual(run([], [1], {1: (False, after(seconds=5), content_changed)}), [])

    def test_without_a_text_to_compare_the_hit_is_unchecked(self):
        hit, = run([], [1], {1: (True, OLD, None)})
        self.assertEqual(hit["channels"]["ann"]["evidence"], "unchecked")

    def test_only_the_lag_behind_the_freshest_channel_counts(self):
        # Gold trails the index here, which one index refresh against a cached proof can produce.
        hits = {hit["key"]: hit["channels"] for hit in
                run([1], [2], {2: (True, OLD, None)}, sql_proof=T0 - dt.timedelta(seconds=150), ann_proof=T0)}
        self.assertAlmostEqual(hits[1]["sql"]["weight"], fusion.decay("exponential", 0.5))
        self.assertEqual(hits[2]["ann"]["weight"], 1.0)
        self.assertEqual(hits[2]["ann"]["evidence"], "unchecked")

    def test_weights_and_baselines(self):
        facts = {1: (True, OLD, False), 2: (True, OLD, False)}
        self.assertEqual(keys(run([1], [2], facts, alpha=2.0)), [1, 2])
        self.assertEqual(keys(run([1], [2], facts, beta=2.0)), [2, 1])
        self.assertEqual(keys(run([1], [2], None, policy="weighted", beta=2.0)), [2, 1])
        self.assertEqual(keys(run([1], [2], None, policy="rrf", beta=2.0)), [1, 2])
        self.assertEqual(keys(run([1], [2], None, policy="post_filter", live={2})), [2])
        with self.assertRaises(ValueError):
            run([1], [2], None)
        with self.assertRaises(ValueError):
            run([1], [2], facts, policy="oracle")


if __name__ == "__main__":
    unittest.main()
