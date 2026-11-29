"""Tests for paperclip/snapshot.sh: the recovery bundle must hold every credential file the factory service loads, and the
factory snapshot must be taken before the bundle is written. A service environment file added without a bundle entry
leaves a restore without that secret."""
import os,pathlib,re,subprocess,tarfile,tempfile,unittest
HERE=pathlib.Path(__file__).resolve().parent
script=HERE.parent/'snapshot.sh'
if not script.exists():script=pathlib.Path('/opt/narimato-paperclip/snapshot.sh')
class SnapshotTests(unittest.TestCase):
 def test_every_service_environment_file_is_in_the_bundle(self):
  unit=(HERE/'narimato-factory.service').read_text();text=script.read_text()
  files=re.findall(r'^EnvironmentFile=-?/(\S+)$',unit,re.M);self.assertIn('etc/paperclip-segmind.env',files)
  self.assertEqual([f for f in files if f not in text],[])
 def test_optional_environment_files_are_added_only_when_present(self):
  text=script.read_text()
  for name in ['classscout','brave','segmind','racket','slg']:self.assertRegex(text,r'if \[ -f /etc/paperclip-'+name+r'\.env \]; then\n  set -- "\$@" etc/paperclip-'+name+r'\.env\nfi')
 def test_dashboard_and_proxy_dependencies_are_preserved(self):
  text=script.read_text()
  for path in ['opt/source-exchange/dashboard','etc/caddy/source-exchange-dashboard.caddy','etc/systemd/system/narimato-factory.service.d']:self.assertIn(path,text)
 def test_bundle_is_written_after_the_factory_snapshot(self):
  text=script.read_text();self.assertLess(text.index('worker.py backup'),text.index('archive_snapshot.py --output'))
 def run_cleanup(self,inside):
  block=script.read_text().split('chmod 600 "$bundle"\n',1)[1].split("printf '%s\\n' \"$bundle\"",1)[0]
  with tempfile.TemporaryDirectory() as folder:
   snapshot=pathlib.Path(folder)/'factory-20260101T000000Z.sqlite3';snapshot.write_bytes(b'snapshot')
   other=pathlib.Path(folder)/'other';other.write_bytes(b'other');bundle=pathlib.Path(folder)/'bundle.tar.gz'
   source=snapshot if inside else other
   with tarfile.open(bundle,'w:gz') as archive:archive.add(source,arcname=str(source).lstrip('/'))
   result=subprocess.run(['sh','-euc',block],env={**os.environ,'bundle':str(bundle),'factory_snapshot':str(snapshot)},capture_output=True,text=True)
   return result.returncode,result.stdout,snapshot.exists()
 def test_loose_snapshot_is_removed_once_the_bundle_holds_it(self):
  self.assertEqual(self.run_cleanup(inside=True),(0,'',False))
 def test_loose_snapshot_is_kept_when_the_bundle_lacks_it(self):
  code,output,kept=self.run_cleanup(inside=False)
  self.assertNotEqual(code,0);self.assertEqual(output,'');self.assertTrue(kept)
if __name__=='__main__':unittest.main()
