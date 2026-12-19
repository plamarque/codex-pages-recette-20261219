import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('reference',Path(__file__).with_name('verifier-reference-pages.py'));r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
class ReferenceTest(unittest.TestCase):
 sha='a'*40
 def get(self,runs,jobs):
  def api(path):return [{'jobs':jobs}] if '/jobs?' in path else [{'workflow_runs':runs}]
  return api
 def runrow(self,id=1,status='completed'):return {'id':id,'head_sha':self.sha,'status':status}
 def test_no_previous_deployment(self):
  self.assertTrue(r.check('example/repo',self.sha,2,1,get=self.get([],[])))
 def test_previous_verification_does_not_block(self):
  self.assertTrue(r.check('example/repo',self.sha,2,1,get=self.get([self.runrow()],[{'name':'deploy','conclusion':'skipped'}])))
 def test_previous_deployment_is_blocked(self):
  with self.assertRaisesRegex(ValueError,'déjà utilisée'):r.check('example/repo',self.sha,2,1,get=self.get([self.runrow()],[{'name':'deploy','conclusion':'success'}]))
 def test_running_previous_execution_is_blocked(self):
  with self.assertRaisesRegex(ValueError,'autre exécution'):r.check('example/repo',self.sha,2,1,get=self.get([self.runrow(status='in_progress')],[]))
 def test_rerun_in_place_is_blocked(self):
  with self.assertRaisesRegex(ValueError,'Ne pas relancer'):r.check('example/repo',self.sha,2,2,get=self.get([],[]))
if __name__=='__main__':unittest.main()
