from tests.legacy.test_manager import developer as d, TestCase, patch
class ThinkingTest(TestCase):
    def setUp(self):
        self.b=d.Brief(name="Example",model="gemma4:12b",manager="gemma4:12b",alternate="qwen3:8b",third="qwen3.6:27b",prompt="game")
        modes=patch.object(d,"thinking_modes",side_effect=d.fallback_modes)
        modes.start()
        self.addCleanup(modes.stop)
    def send(self,b,plan,cut=0):
        with patch.object(d.httpx,"post") as post:
            post.side_effect=[d.httpx.Response(200,request=d.httpx.Request("POST","http://ollama:11434/api/chat"),json={"done_reason":"length","message":{"content":"partial"}})]*cut+[d.httpx.Response(200,request=d.httpx.Request("POST","http://ollama:11434/api/chat"),json={"message":{"content":"ok"}})]
            self.assertEqual(d.generate(b,"test",{},plan),"ok")
            return [x.kwargs["json"].get("think") for x in post.call_args_list]
    def test_roles(self):
        for mode in ["assign","assess","independent","choose","review","inspect","challenge","final","diagnose"]:
            self.assertEqual(self.send(self.b,mode),[True])
        self.assertEqual(self.send(self.b,"patch"),[False])
        self.b.thinking.third="on"
        w=self.b.model_copy(update={"model":self.b.third,"_think_slot":d.slot("Developer",self.b.third,self.b)})
        self.assertEqual(self.send(w,"lines"),[True])
        self.assertEqual(d.Brief.model_validate_json(self.b.model_dump_json()).thinking.third,"on")
    def test_retry(self):
        self.assertEqual(self.send(self.b,"review",1),[True,False])
        with self.assertRaises(ValueError):self.send(self.b,"review",2)
        with self.assertRaises(ValueError):self.send(self.b,"patch",1)
    def test_levels(self):
        self.b.model="gpt-oss:20b"
        self.b.thinking.manager="medium"
        self.assertEqual(self.send(self.b,"assign",1),["medium","low"])
        self.assertEqual(self.send(self.b,"final"),["high"])
        self.assertEqual(self.send(self.b,"patch"),["low"])
    def test_auto(self):
        self.b.thinking.reviewer="auto"
        self.assertEqual(self.send(self.b,"review"),[None])
        self.b.model="devstral"
        self.assertEqual(self.send(self.b,"review"),[None])
    def test_discovery(self):
        with patch.object(d.httpx,"Client") as cl:
            show=cl.return_value.__enter__.return_value.post.return_value
            for i,(values,want) in enumerate([([False],[]),([True,False],["off","on"]),(["low","medium","high"],["low","medium","high"])]):
                show.json.return_value={"thinking":{"values":values}}
                self.assertEqual(d.discover_modes("fake",i),want)
