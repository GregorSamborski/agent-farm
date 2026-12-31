import base64
import unittest
from pathlib import Path
import ticket_qa
import qa_scope

class Planning(unittest.TestCase):
    def test_handler(self):
        code=b"item.addEventListener('click',()=>item.classList.add('selected'))"
        bundle={"app.js":{"data":base64.b64encode(code).decode()}}
        self.assertIn("selected",ticket_qa.current_handlers(bundle)[0]["text"])

    def test_transition(self):
        steps=[dict(action="visible",selector=".item:not(.selected)"),
               dict(action="click",selector=".item"),
               dict(action="visible",selector=".item.selected")]
        self.assertTrue(qa_scope.state_transition(steps))
        self.assertFalse(qa_scope.state_transition(steps[1:]))
        self.assertFalse(qa_scope.state_transition(steps[::2]))

    def test_mobile(self):
        css=(Path(__file__).resolve().parents[1]/"ui/views/developer.html").read_text().split("</style>")[0]
        mobile=css.rsplit("@media(max-width:760px)",1)[1]
        self.assertIn("#out{order:-2",mobile)
        self.assertIn("#buildSide{order:-1",mobile)
        self.assertIn("max-height:none;overflow:visible",mobile)
