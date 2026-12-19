import importlib.util,io,tarfile,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('verifier',Path(__file__).with_name('verifier-site.py'));v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class VerifySiteTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.tar=Path(self.tmp.name)/'artifact.tar'
  with tarfile.open(self.tar,'w') as t:
   for name,data in [('index.html',b'page'),('image.svg',b'image'),('.nojekyll',b''),('CNAME',b'example.invalid')]:
    info=tarfile.TarInfo('./'+name);info.size=len(data);t.addfile(info,io.BytesIO(data))
 def test_matches_all_public_files_and_root(self):
  def get(url):return 200,{},b'image' if url.endswith('image.svg') else b'page'
  self.assertEqual(v.verify(self.tar,'https://example.invalid/',timeout=0,fetch=get),3)
 def test_rejects_stale_response(self):
  with self.assertRaisesRegex(ValueError,'Réponses Pages non conformes'):v.verify(self.tar,'https://example.invalid/',timeout=0,fetch=lambda url:(200,{},b'old'))
 def test_rejects_noindex_header(self):
  with self.assertRaisesRegex(ValueError,'Réponses Pages non conformes'):v.verify(self.tar,'https://example.invalid/',timeout=0,fetch=lambda url:(200,{'X-Robots-Tag':'noindex'},b'page'))
 def test_rejects_unsafe_artifact(self):
  with tarfile.open(self.tar,'w') as t:
   info=tarfile.TarInfo('../outside');info.size=1;t.addfile(info,io.BytesIO(b'x'))
  with self.assertRaisesRegex(ValueError,'non sûre'):v.files_from_artifact(self.tar)
if __name__=='__main__':unittest.main()
