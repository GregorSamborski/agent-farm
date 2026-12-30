from tests.legacy import test_manager as tm
from developer import Brief, consult, FarmAgentPause


class PanelRetry(tm.TestCase):
    def trial(self, choices):
        b = Brief(
            name="Test",
            prompt="Counter",
            model="dev",
            manager="boss",
            reviewer="review",
            panel=["dev", "backup"],
        )

        vote = tm.output(dict(
            items=[dict(
                number=1,
                status="implemented",
                reason="Counter exists",
                quote="let x=0;",
            )],
            preserve=[],
        ))

        replies = [vote] * 3 + [
            tm.output(dict(choices=v, reason="test"))
            for v in choices
        ]

        state = {"log": []}

        with tm.patch("developer.generate", side_effect=replies):
            consult(
                b,
                {"app.js": "let x=0;"},
                ["Counter"],
                tm.OK,
                lambda *_: None,
                state,
            )

        return state

    def test_correct(self):
        r = self.trial([[1, 2, 3], [2]])
        self.assertEqual(r["selection"]["models"], ["dev"])

    def test_reject(self):
        with self.assertRaisesRegex(
            FarmAgentPause,
            "Invalid panel selection twice",
        ):
            self.trial([[0], [4]])