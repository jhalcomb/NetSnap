import tempfile, unittest, zipfile, json
from pathlib import Path
from unittest.mock import patch, MagicMock
from models import Device, Credentials
from gui_collect import collect_one, run_collection, test_device as probe
from diagnostics import write_diagnostics
class Diagnostics(unittest.TestCase):
 def device(self): return Device('SW','192.0.2.1','C9300',os_type='iosxe',role='switch',credential_profile='network')
 def test_failure_report(self):
  with tempfile.TemporaryDirectory() as tmp, patch('gui_collect.connect',side_effect=TimeoutError('banner timeout privatepassword')):
   d=self.device(); path=Path(tmp)/'job'; progress=[]
   r=run_collection([d],{'network':Credentials('netuser','privatepassword')},'l2',True,path,lambda *a:progress.append(a))
   self.assertEqual(progress[-1],(1,1,0,0,1,0)); self.assertIn('session initialization',r['failure_details'][0]['error']); self.assertNotIn('privatepassword',str(r))
   with zipfile.ZipFile(path/'reports.zip') as z: self.assertIn('index.html',z.namelist()); self.assertEqual(len(z.namelist()),2)
   with zipfile.ZipFile(path/'NetMapExportL2.zip') as z: self.assertEqual(json.loads(z.read('manifest.json'))['profile'],'l2')
 def test_probe_runs_command(self):
  with patch('gui_collect.connect') as c:
   conn=c.return_value.__enter__.return_value; conn.send_command.return_value='Cisco IOS XE'
   d=self.device(); self.assertEqual(probe(d,Credentials('u','p'),True,30,120),'success'); conn.send_command.assert_called_once_with('show version',read_timeout=120)
 def test_all_commands_failed(self):
  with patch('gui_collect.connect') as c:
   c.return_value.__enter__.return_value.send_command.side_effect=TimeoutError('prompt timeout')
   d=self.device(); self.assertIn('No successful commands',collect_one(d,Credentials('user','password'),'l2',True)); self.assertEqual(d.collection_status,'failed')

 def test_shareable_archive_excludes_credentials_and_command_output(self):
  class NetmikoAuthenticationException(Exception):
   pass

  credentials = {'network': Credentials('private-user', 'private-password')}
  with tempfile.TemporaryDirectory() as tmp, patch('gui_collect.connect') as connect:
   path = Path(tmp) / 'job'
   successful = MagicMock()
   successful.__enter__.return_value.send_command.return_value = 'raw-device-output'
   connect.side_effect = [NetmikoAuthenticationException('private-user private-password'), successful]
   failed_device, successful_device = self.device(), self.device()
   successful_device.hostname, successful_device.ip = 'SW2', '192.0.2.2'
   results = []
   run_collection([failed_device, successful_device], credentials, 'l2', True, path,
                  lambda *args: None, diagnostics=results)
   write_diagnostics(path, {'error': 'private-password'}, results, credentials)
   with zipfile.ZipFile(path / 'diagnostics.zip') as archive:
    content = b''.join(archive.read(name) for name in archive.namelist())
    for secret in (b'private-user', b'private-password', b'raw-device-output'):
     self.assertNotIn(secret, content)
    self.assertIn(b'Authentication rejected', content)
