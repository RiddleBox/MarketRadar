"""Offline contract probe. Run: python -m research.pipeline_contract_probe
No production runner, database, LLM, feed, orders, credentials or scheduler.
The fake judge verifies shape, not model quality; all identities are synthetic.
"""
import ast
import json
from pathlib import Path
from types import SimpleNamespace

from core.schemas import Market, MarketSignal, OpportunityObject, PriorityLevel
from m1_5_implicit_reasoner.inferencer import LLMImplicitSignalInferencer
from m3_judgment.implicit_signal_adapter import ImplicitSignalAdapter

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def method(path, cls, name):
    tree = ast.parse(source(path))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    return next((n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == name), None)


class FixtureClient:
    def __init__(self, payload):
        self.payload = payload
        self.error = None

    def chat_json(self, *args, **kwargs):
        # Adapter is for THIS fixture only, not exposed to the live client.
        try:
            result = json.loads(self.payload)
            if not isinstance(result["target_identification"]["opportunities"], list):
                raise ValueError("opportunities must be a list")
            return result
        except (ValueError, TypeError, KeyError) as exc:
            self.error = type(exc).__name__
            raise


class FixtureJudge:
    def judge(self, signals, historical_signals=None, batch_id=None):
        assert all(isinstance(s, MarketSignal) for s in signals)
        return [SimpleNamespace(priority_level=PriorityLevel.WATCH,
                                target_markets=s.affected_markets) for s in signals]


def probe(payload, judge=None):
    fake = FixtureClient(payload)
    engine = LLMImplicitSignalInferencer(fake, None)
    try:
        implicit = engine.infer({"title": "Synthetic warehouse", "content": "Fixture only."})
        if fake.error:  # Upstream catches errors and returns [].
            return {"status": "failed", "stage": "inference", "reason": fake.error}
        signals = [ImplicitSignalAdapter.to_market_signal(s) for s in implicit]
    except Exception as exc:
        return {"status": "failed", "stage": "infer_or_adapt", "reason": type(exc).__name__}
    try:
        opps = (judge or FixtureJudge()).judge(signals=signals)
        rows = [[o.priority_level.value, [m.value for m in o.target_markets]] for o in opps]
    except Exception as exc:
        return {"status": "failed", "stage": "judgment_or_render", "reason": type(exc).__name__}
    return {"status": "ready" if rows else "empty", "signals": len(signals), "rows": rows,
            "chain_survives_signal_serialization": (
                "metadata" in signals[0].model_dump() if signals else None)}


def main():
    # Detect changes to assumptions rather than claiming stale master findings.
    llm = "core/llm_client.py"
    assert method(llm, "LLMClient", "chat_json") is None
    assert method(llm, "LLMClient", "chat_completion") is not None
    assert not hasattr(ImplicitSignalAdapter, "convert")
    assert {"priority_level", "target_markets"} <= OpportunityObject.model_fields.keys()
    assert not ({"opportunity_priority", "market"} & OpportunityObject.model_fields.keys())
    j = method("m3_judgment/judgment_engine.py", "JudgmentEngine", "judge")
    assert [a.arg for a in j.args.args] == ["self", "signals", "historical_signals", "batch_id"]
    r = ast.parse(source("run_daily_pipeline.py"))
    step = next(n for n in r.body if isinstance(n, ast.FunctionDef) and n.name == "step_m3_judge")
    call = next(n for n in ast.walk(step) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == "judge")
    # Replay actual keyword names against a signature-checked fixture; no runner executes.
    try:
        FixtureJudge().judge(**{kw.arg: [] for kw in call.keywords})
    except TypeError as exc:
        assert "markets" in str(exc)
    else:
        raise AssertionError("old call no longer fails: update probe")
    sig = {"industry_sector": "fixture", "target_symbols": ["FIXTURE_ONLY"],
           "opportunity_description": "Synthetic upstream effect", "confidence": 0.8}
    payload = {"target_identification": {"opportunities": [sig]},
               "causal_chain": [{"from_concept": "fixture-a", "to_concept": "fixture-b",
                                 "relation_type": "demand_shifts", "confidence": 0.8}]}
    result = probe(json.dumps(payload))
    assert result == {"status": "ready", "signals": 1, "rows": [["watch", ["US"]]],
                      "chain_survives_signal_serialization": False}, result
    no_event = probe('{"target_identification":{"opportunities":[]}}')
    malformed = probe("not-json")
    missing = probe("{}")
    assert [no_event["status"], malformed["status"], missing["status"]] == ["empty", "failed", "failed"]
    print(json.dumps([result, no_event, malformed, missing], ensure_ascii=False))


if __name__ == "__main__":
    main()
