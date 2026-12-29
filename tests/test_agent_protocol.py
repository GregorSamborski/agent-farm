import json
import unittest
from unittest.mock import patch, Mock
import httpx
import agent_protocol as protocol
import visual_qa


def call(name,args):
    return dict(function=dict(name=name,arguments=args))


class Protocol(unittest.TestCase):
    def test_native_reads(self):
        calls=[call("read",dict(path="app.js")),call("read_file",'{"path":"index.html"}')]
        reads=json.loads(protocol.native("ws_read",calls))["reads"]
        self.assertEqual([x["path"] for x in reads],["app.js","index.html"])
        self.assertEqual(json.loads(protocol.native("ws_tool",[call("search",dict(query="counter"))]))["action"],"search")

    def test_reject(self):
        for calls in ([call("exec",{})],[call("read",dict(path="../private"))],
                      [call("read",dict(path="main.js",command="ignored"))],
                      [call("read",dict(path="x"))]*2,[call("search",{})]):
            with self.assertRaises(ValueError):protocol.native("ws_tool",calls)

    def test_ids(self):
        items=[dict(tag="BUTTON",text="Blue (45)"),dict(tag="canvas",id="game")]
        controls=protocol.catalog(dict(elements=items))
        raw=json.dumps(dict(steps=[dict(action="click",selector="@1",x=0,y=0),
                                   dict(action="click",selector="@2",x=17,y=28)]))
        steps=visual_qa.Sequence.model_validate_json(protocol.resolve(raw,controls)).steps
        self.assertEqual((steps[0].selector,steps[0].label,steps[0].x),("button","Blue (45)",-1))
        self.assertEqual((steps[1].selector,steps[1].x),("#game",17))
        with self.assertRaises(ValueError):protocol.resolve(raw.replace("@2","@9"),controls)
        self.assertFalse(protocol.catalog(dict(elements=[items[0],items[0]])))

    def test_router_tool_only(self):
        import external_models as em
        calls=[call("read_file",'{"path":"app.js"}')]
        reply=dict(choices=[dict(message=dict(content=None,tool_calls=calls),finish_reason="tool_calls")])
        args=dict(model=em.FREE,options=dict(num_predict=512),messages=[])
        with patch.object(em,"models",return_value=[em.FREE]),patch.dict("os.environ",FARM_OPENROUTER_API_KEY="test"),patch.object(httpx,"post",return_value=httpx.Response(200,json=reply)):
            msg=em.chat(args,10,zero=True).json()["message"]
        self.assertEqual(msg["tool_calls"],calls)

    def test_stream(self):
        import farm_live
        calls=[call("read",dict(path="main.js"))]
        chunks=[dict(message=dict(tool_calls=calls)),dict(done=True,message=dict(content=""))]
        stream=httpx.Response(200,request=httpx.Request("POST","http://test"),text="\n".join(map(json.dumps,chunks)))
        with patch.object(httpx,"stream") as mock,patch.object(farm_live,"emit"):
            mock.return_value.__enter__.return_value=stream
            result=farm_live.chat(None,Mock(model="local"),{},10,{})
        self.assertEqual(result.json()["message"]["tool_calls"],calls)


class Integration(unittest.TestCase):
    def setUp(self):
        import developer as d
        self.d=d
        self.b=d.Brief(name="test",prompt="Build counter",workspace="demo",model="gpt-oss:20b",
                       thinking=dict(model="high"),adaptive=True,context_tokens=65536,output_tokens=16384)
        token=d.call_state.set(dict(log=[]))
        self.addCleanup(d.call_state.reset,token)
        modes=patch.object(d,"thinking_modes",return_value=["low","medium","high"])
        modes.start()
        self.addCleanup(modes.stop)

    def reply(self,content="",reason="stop",**kw):
        return httpx.Response(200,request=httpx.Request("POST","http://test"),
                              json=dict(done_reason=reason,message=dict(content=content,**kw)))

    def test_native_no_retry(self):
        calls=[call("read_file",dict(path="main.js"))]
        with patch("recovery.request",return_value=self.reply(tool_calls=calls)) as send:
            result=self.d._generate(self.b,"read",{},"ws_read")
        self.assertEqual(json.loads(result)["reads"][0]["path"],"main.js")
        send.assert_called_once()
        self.assertEqual(self.d.call_state.get()["response_diagnostics"][-1]["shape"],"tool_calls")
        self.assertNotIn("resource_events",self.d.call_state.get())

    def test_control_schema(self):
        packet=dict(_images=["image"],elements=[dict(tag="BUTTON",text="Blue")])
        with patch("recovery.request",return_value=self.reply('{"steps":[]}')) as send:
            self.d._generate(self.b,"plan",packet,"visual_plan")
        args=send.call_args.args[1]
        self.assertEqual(args["format"]["$defs"]["Action"]["properties"]["selector"]["enum"],["","@1"])
        self.assertEqual(json.loads(args["messages"][1]["content"])["control_ids"]["@1"]["caption"],"Blue")

    def test_thinking(self):
        profiles={}
        def store(key,settings=None):
            if settings:profiles[key]=settings
            return profiles.get(key,{})
        modes=[]
        def ask(b,args,*a,**kw):
            modes.append(args["think"])
            if len(modes)==1:return self.reply(reason="length")
            return self.reply(json.dumps(dict(edits=[dict(path="main.js",search="1",replace="2")])))
        with patch("inference_profile.profile",side_effect=store),patch("recovery.request",side_effect=ask):
            for _ in range(2):self.d._generate(self.b,"edit",{},"ws_edit")
            self.d._generate(self.b.model_copy(update=dict(adaptive=False)),"edit",{},"ws_edit")
        self.assertEqual(modes,["high","low","low","high"])
