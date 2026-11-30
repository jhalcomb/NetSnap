import unittest, tempfile, zipfile, json
from pathlib import Path
from models import Device, CommandResult
from snapshot import write_snapshot
from platform_detection import detect_platform
from topology_profiles import commands_for
class SnapshotTests(unittest.TestCase):
 def test_snapshot_excludes_profile(self):
  d=Device('SW','192.0.2.1','C9300',credential_profile='private',command_results=[CommandResult('show version','test')]);
  with tempfile.TemporaryDirectory() as t:
   p=write_snapshot(Path(t)/'a.zip',[d]);
   with zipfile.ZipFile(p) as z:
    r=json.loads(z.read('inventory.json'))[0]; self.assertNotIn('credential_profile',r); self.assertEqual(r['command_results'][0]['output'],'test')
 def test_l2_and_l3(self):
  info=detect_platform(Device('SW','192.0.2.1','C9300')); self.assertIn('show lldp neighbors detail',commands_for(info,'l2')); self.assertIn('show ip ospf neighbor',commands_for(info,'l3'))
 def test_new_platforms(self):
  self.assertEqual(detect_platform(Device('FW','192.0.2.1','Palo Alto PA-3220')).netmiko_type,'paloalto_panos'); self.assertEqual(detect_platform(Device('WLC','192.0.2.2','C9800')).role,'wlc')
