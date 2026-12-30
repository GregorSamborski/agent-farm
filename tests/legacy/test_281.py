import io,json,httpx
from tests.legacy import test_manager as tm
import response_stats as stats, farm_live,experiments
d=tm.developer

class Diagnostics(tm.TestCase):
    def test_retry(self):
        state={}
        token=d.call_state.set(state)
        self.addCleanup(d.call_state.reset,token)
        b=d.Brief(name="test",prompt="inspect",model="dev",workspace="a")
        replies=[httpx.Response(200,request=httpx.Request("POST",farm_live.URL),json=dict(message=msg,done_reason="stop",eval_count=17)) for msg in
            (dict(thinking="sensitive",tool_calls=[dict(arguments="secret")]),dict(content='{"reads":[]}'))]
        with tm.patch("recovery.request",side_effect=replies):
            self.assertEqual(d._generate(b,"read",{},"ws_read"),'{"reads":[]}')
        a,z=state["response_diagnostics"]
        self.assertEqual((a["shape"],a["thinking"],a["tool_calls"],z["attempt"],z["shape"]),("missing",9,1,2,"json:dict"))
        self.assertNotIn("sensitive",str(state))
        self.assertNotIn("secret",str(state))

    def test_live(self):
        data=[dict(message=dict(thinking="hidden")),dict(message=dict(tool_calls=[{"args":"secret"}])),dict(done=True,message=dict(content=" "))]
        with tm.patch("httpx.stream") as stream:
            stream.return_value.__enter__.return_value=httpx.Response(200,request=httpx.Request("POST",farm_live.URL),text="\n".join(map(json.dumps,data)))
            resp=farm_live.chat(io.BytesIO(),d.Brief(name="test",prompt="inspect",model="dev"),{},5,{})
        state={"log":[]}
        stats.record(state,"dev","ws_read",0,dict(options=dict(num_predict=100)),resp,resp.json())
        result={"log":[]}
        experiments.merge(result,state)
        row=result["response_diagnostics"][0]
        self.assertEqual((row["parts"],row["thinking"],row["tool_calls"],row["shape"]),(3,6,1,"whitespace"))
        self.assertNotIn("hidden",str(result))
        self.assertNotIn("secret",str(result))
