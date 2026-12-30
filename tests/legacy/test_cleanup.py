from tests.legacy import test_manager as tm
from tests.legacy.test_manager import jobs,output
class Cleanup(tm.TestCase):
    setUp=tm.Team.setUp
    def add(self,id,parent='',retry='',status='done',agent='developer'):
        with jobs.engine.begin() as db:
            db.execute(jobs.tasks.insert().values(id=id,agent=agent,created=0,due=0,attempts=0,
                status=status,text=output(dict(name="Same",parent=parent,retry_of=retry)),result={"files":{"app.js":"test"}}))
    def remove(self,root,ids,confirm=None):
        return self.client.post('/projects/delete',json=dict(root=root,ids=ids,confirmation=confirm or ('DELETE ALL' if root=='*' else 'DELETE PROJECT')))
    def test_project(self):
        self.add('one')
        self.add('child','one',status='paused')
        self.add('restart',retry='child',status='failed')
        self.add('two',status='running')
        self.assertEqual(self.remove('one',['one','child','restart']).json(),dict(deleted=3,projects=1))
        self.assertEqual(self.client.get('/projects/child/log').status_code,404)
        self.assertEqual(self.client.get('/projects').json()[0]['id'],'two')
    def test_active(self):
        self.add('one')
        self.add('two',status='queued')
        self.assertEqual(self.remove('*',['one','two']).status_code,409)
        self.assertEqual(len(self.client.get('/projects').json()),2)
    def test_stale(self):
        self.add('one')
        self.add('child','one')
        self.assertEqual(self.remove('one',['one']).status_code,409)
        self.assertEqual(self.remove('child',['child']).status_code,409)
        self.assertEqual(self.remove('*',['one','child'],'DELETE PROJECT').status_code,422)
        self.assertEqual(len(self.client.get('/projects').json()),2)
    def test_all(self):
        self.add('one')
        self.add('two')
        self.add('other',agent='benchmark')
        self.assertEqual(self.remove('*',['one','two']).json(),dict(deleted=2,projects=2))
        self.assertEqual(self.client.get('/projects').json(),[])
        self.assertEqual(self.client.get('/tasks/other').status_code,200)
