import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import developer as d
import recovery
import workspace_plan as wp

BRIEF="""Keep existing gameplay.

1. Introduce five enemy types:
   - Normal: standard statistics.
   - Runner: 60% HP, 180% speed.
   - Tank: 400% HP, 55% speed.
   - Elite: 250% HP, 120% speed.
   - Boss: 1500% HP, 60% speed.

2. Introduce special enemies progressively:
   - Wave 1 remains unchanged.
   - Runners from wave 2.
   - Tanks from wave 3.
   - Elites from wave 6.
   - One additional Boss every fifth wave.

3. Increase enemy health by 15% per wave,
   compounded from wave 1.
   Gradually increase enemy count.

4. Make enemy types visually distinguishable using
   different sizes, colours and visible health bars.

5. Balance gold rewards so that players cannot easily
   accumulate excessive unused gold.

6. Display enemy type statistics and wave information
   without cluttering the existing interface.

7. Keep all balancing parameters configurable in the
   existing configuration structure.

8. Preserve compatibility with existing regression tests.
   Use deterministic seeded randomness for automated QA.
   Verify enemy statistics, progression, boss spawning,
   damage and rewards using deterministic tests.
   Use virtual time for browser gameplay verification.

Do not rewrite the entire game."""


class WorkspacePlanning(unittest.TestCase):
    def test_brief(self):
        items=wp.parse(BRIEF)
        self.assertEqual(len(items),8)
        self.assertIn("1500%",items[0])
        self.assertIn("fifth wave",items[1])
        self.assertIn("compounded",items[2])
        self.assertTrue(items[-1].endswith("verification."))
        self.assertIsNone(d.manual_steps(BRIEF))

    def test_limits(self):
        self.assertIsNone(wp.parse("One ordinary task"))
        self.assertEqual(wp.parse("1) A\n  1. sub\n  2. detail\n2) B"),["A 1. sub 2. detail","B"])
        for bad in ["1. First\n3. Missing","1. Same\n2. Same","1. A\n2. "+"x"*451,
                    "\n".join(f"{i}. Task {i}" for i in range(1,14))]:
            with self.assertRaises(ValueError):wp.parse(bad)

    def test_correction(self):
        items=wp.parse("\n".join(f"{i}. Task {i}" for i in range(1,13)))
        rows=[dict(task=x,owner="primary",check="Observe "+x) for x in items]
        cfg=SimpleNamespace(workspace="w",autonomy=True)
        token=d.call_state.set(dict(log=[]))
        try:
            from unittest.mock import Mock
            call=Mock(side_effect=[json.dumps(dict(tickets=rows[:1])),json.dumps(dict(tickets=rows[::-1]))])
            answer=recovery.role_call(cfg,"plan",dict(ordered_tasks=items),"assign",call)
            plan=d.WorkspacePlan.model_validate_json(answer)
            self.assertEqual([x.task for x in d.ordered_tickets(plan.tickets,items)],items)
            self.assertEqual(call.call_count,2)
            with self.assertRaises(ValueError):d.QueuePlan.model_validate_json(answer)
        finally:d.call_state.reset(token)

    def test_preview(self):
        from fastapi.testclient import TestClient
        from fastapi import FastAPI
        app=FastAPI()
        d.mount(app)
        client=TestClient(app)
        with patch.object(d,"generate",side_effect=AssertionError("No model needed")):
            r=client.post("/developer/plan-preview",json={"prompt":BRIEF})
            self.assertEqual(r.json()["steps"],wp.parse(BRIEF))
            self.assertEqual(client.post("/developer/plan-preview",json={"prompt":"1. X\n3. Y"}).status_code,422)
