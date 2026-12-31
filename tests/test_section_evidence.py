import base64, unittest
from types import SimpleNamespace
import visual_qa as v

class Evidence(unittest.TestCase):
    def setUp(self):
        html='<section class="hero"></section>'+''.join('<section id="'+i+'"></section>' for i in ['about','team','workflow','features','status'])
        self.files={'index.html':{'data':base64.b64encode(html.encode()).decode()}}
        self.packet=dict(targets=[dict(target=0,name='Verify that all cards and section containers render with distinct borders and shadows in style.css.')])
        self.state=dict(log=[])
    def test_extra_landmark(self):
        raw=v.section_sweep(self.packet,self.files,'index.html')
        self.assertEqual(len(v.Sequence.model_validate_json(raw).steps),5)
    def test_retry(self):
        cache=v.session_cache(self.state,self.files,'index.html',self.packet)
        cache['section_facts']={k:{} for k in ['#about','#team','#workflow']}
        def run(*args,**kwargs):
            steps=kwargs['cases'][0]['steps']
            self.assertEqual([a['selector'] for a in steps],['#features','#status'])
            frames=[dict(image='initial')]+[dict(image=a['selector'],action=a,scroll_evidence=dict(selector=a['selector'],section=True,in_viewport=True)) for a in steps]
            return dict(qa_results=[dict(status='CAPTURED',frames=frames)])
        v.capture(SimpleNamespace(check=run),None,'',self.packet,[],self.state,self.files,'index.html',lambda *a:None)
        self.assertEqual(len(cache['section_facts']),5)
        self.files['style.css']=dict(data='YQ==')
        self.assertNotIn('section_facts',v.session_cache(self.state,self.files,'index.html',self.packet))
