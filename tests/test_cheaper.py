"""Offline regression tests: python -m unittest discover -s tests -p test_cheaper.py -v"""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import agent
import db
from tools import budget

with patch.object(db, "init"):
    import main


def context():
    trip = {"destination": {"country": "US"}, "travelers": 1, "tier": "budget",
            "budget_usd": 5000, "flex": True, "depart": "2027-04-10", "return": "2027-04-13"}
    flight = dict(id="F1", outbound=trip["depart"], **{"return": trip["return"]}, total_usd=300,
                  airlines="Airline", stops=0, via=[], duration_min=120, depart_time="", arrive_time="",
                  flight_numbers=[], link_id=None)
    hotel = dict(id="H1", name="Hotel", check_in=trip["depart"], check_out=trip["return"],
                 nights=3, rooms=1, total_usd=300, nightly_usd=100, stars=3, rating=4,
                 reviews=100, km_to_center=1, km_to_stops=1, amenities=[], link_id=None)
    stop = dict(id="A1", name="Park", fee_usd=0, open_status="open")
    day = dict(stops=[stop], dinner=None, capacity=3)
    ctx = agent.RunContext(trip, flights={"F1": flight}, hotels={"H1": hotel}, prices="demo",
                           guide={"activities": [stop]},
                           day_plan=dict(flight_id="F1", hotel_id="H1", days=[day],
                                         closed_conflicts=0, unscheduled=[]))
    agent._finalize(ctx, ARGS)
    ctx.ledger = {**ctx.final["ledger"], "flight_id": "F1", "hotel_id": "H1"}
    return ctx


ARGS = dict(flight_id="F1", hotel_id="H1", headline="A park break", summary="Explore the park", tips=[])


def response(calls=()):
    items = [SimpleNamespace(model_dump=lambda exclude_none, call=call: call) for call in calls]
    return SimpleNamespace(status="completed", output=items, output_text="No further savings found.")


def finalize_call():
    import json
    return dict(type="function_call", name="finalize_plan", arguments=json.dumps(ARGS), call_id="call1")


class CheaperTests(unittest.TestCase):
    def test_finalize_uses_saved_all_in_total_not_budget(self):
        for difference in (0, 1, 100):
            with self.subTest(difference=difference):
                ctx = context()
                original = deepcopy(ctx.final)
                ctx.hotels["H1"]["total_usd"] += difference
                with self.assertRaisesRegex(ValueError, "must be below the saved plan"):
                    agent._run_tool(ctx, "finalize_plan", ARGS, original["ledger"]["total_usd"])
                self.assertEqual(ctx.final, original)

    def test_one_cent_saving_is_accepted(self):
        ctx = context()
        target = ctx.final["ledger"]["total_usd"]
        ctx.hotels["H1"]["total_usd"] -= .01
        result = agent._run_tool(ctx, "finalize_plan", ARGS, target)
        self.assertEqual(result["status"], "published")
        self.assertEqual(ctx.final["ledger"]["total_usd"], round(target - .01, 2))

    def test_cheaper_invalid_revision_is_rejected(self):
        ctx = context()
        original = deepcopy(ctx.final)
        ctx.hotels["H1"]["total_usd"] -= 100
        ctx.day_plan["closed_conflicts"] = 1
        with self.assertRaisesRegex(ValueError, "closed"):
            agent._run_tool(ctx, "finalize_plan", ARGS, original["ledger"]["total_usd"])
        self.assertEqual(ctx.final, original)

    def test_ledger_reports_original_target(self):
        ctx = context()
        target = ctx.final["ledger"]["total_usd"]
        ctx.hotels["H1"]["total_usd"] += 100
        result = agent._run_tool(ctx, "budget_ledger", ARGS, target)
        self.assertEqual(result["cheaper_than_usd"], target)
        self.assertGreater(result["total_usd"], target)

    def test_target_survives_nudge(self):
        ctx = context()
        original = deepcopy(ctx.final)
        client = Mock()
        client.responses.create.side_effect = [response(), response([finalize_call()]), response(), response()]
        result = agent.run(client, ctx, "Make it cheaper")
        self.assertFalse(result["published"])
        self.assertEqual(ctx.final, original)
        rejection = next(t for t in ctx.trace if t["tool"] == "finalize_plan")
        self.assertTrue(rejection["error"])
        self.assertIn("must be below the saved plan", rejection["output"]["error"])
        prompt = client.responses.create.call_args_list[0].kwargs["input"][1]["content"]
        self.assertIn(f"strictly below {original['ledger']['total_usd']:.2f} USD", prompt)

    def test_small_saving_does_not_trigger_cheaper_nudge(self):
        ctx = context()
        ctx.hotels["H1"]["total_usd"] -= .01
        client = Mock()
        client.responses.create.side_effect = [response([finalize_call()]), response()]
        result = agent.run(client, ctx, "Make it cheaper")
        self.assertTrue(result["published"])
        self.assertFalse(any(t["tool"] == "(nudge: cheaper)" for t in ctx.trace))

    def test_refine_saves_only_cheaper_published_revision(self):
        for delta, published in [(0, True), (100, True), (-100, False), (-100, True)]:
            with self.subTest(delta=delta, published=published):
                ctx = context()
                original = deepcopy(ctx.final)
                original_day_plan, original_ledger = deepcopy(ctx.day_plan), deepcopy(ctx.ledger)

                def run(_, working, message):
                    working.final = deepcopy(original)
                    working.final["ledger"]["total_usd"] += delta
                    working.day_plan = {"candidate": True}
                    working.ledger = {"candidate": True}
                    working.history.append({"role": "agent", "text": "Candidate"})
                    return dict(summary="Candidate", plan=working.final, published=published,
                                trace=[], seconds=0, tool_calls=1, serp_calls=0)

                with patch.object(db, "load_plan", return_value=ctx.state()), \
                     patch.object(db, "save_plan", return_value="saved") as save, \
                     patch.object(main, "_check_access"), patch.object(main, "client"), \
                     patch.object(agent, "run", side_effect=run):
                    result = asyncio.run(main.refine("saved", main.RefineIn(message="Make it cheaper"), None))
                saved = save.call_args.args[0]
                if delta < 0 and published:
                    self.assertTrue(result["published"])
                    self.assertLess(saved["final"]["ledger"]["total_usd"], original["ledger"]["total_usd"])
                else:
                    self.assertFalse(result["published"])
                    self.assertEqual(result["plan"], original)
                    self.assertEqual(saved["final"], original)
                    self.assertEqual(saved["day_plan"], original_day_plan)
                    self.assertEqual(saved["ledger"], original_ledger)
                    self.assertIn("kept your original plan", result["summary"])
                    self.assertIn("estimate", result["summary"])
                    self.assertEqual(saved["history"][-1]["text"], result["summary"])

    def test_one_fewer_night_is_an_estimate(self):
        ctx = context()
        lever = next(l for l in ctx.final["ledger"]["levers"] if l["lever"] == "one_fewer_night")
        self.assertTrue(lever["estimate"])
        self.assertEqual(lever["saves_usd"], 100 + budget.daily("US")["budget"])
        self.assertIn("reprice flights, hotel and the all-in trip", lever["detail"])


if __name__ == "__main__":
    unittest.main()
