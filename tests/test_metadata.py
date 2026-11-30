import unittest,sys,types, tempfile,json,zipfile
from pathlib import Path
from unittest.mock import patch
from models import Device
from snapshot import write_snapshot
class MetadataTests(unittest.TestCase):
 def test_site_assignment(self):
  with patch.dict(sys.modules,{'dnacentersdk':types.SimpleNamespace(api=None)}):
   from inventory.catalyst_center import CatalystCenterInventory
   c=CatalystCenterInventory.__new__(CatalystCenterInventory)
   def sites(**kw): return {'response':[{'id':kw['type'],'siteNameHierarchy':'Global/Campus/Building'+('/Floor' if kw['type']=='floor' else '')}]}
   c.dnac=types.SimpleNamespace(sites=types.SimpleNamespace(get_site=sites,get_membership=lambda **kw:{'device':[{'response':[{'id':'abc'}]}]}))
   d=Device('SW','192.0.2.1','C9300',inventory_id='abc'); c.enrich_sites([d]); self.assertEqual(d.building,'Global/Campus/Building'); self.assertEqual(d.floor,'Global/Campus/Building/Floor')
 def test_metadata_snapshot(self):
  with tempfile.TemporaryDirectory() as t:
   p=write_snapshot(Path(t)/'x.zip',[Device('SW','192.0.2.1','C9300',building='A')],kind='metadata')
   with zipfile.ZipFile(p) as z:
    self.assertEqual(json.loads(z.read('manifest.json'))['kind'],'metadata'); self.assertEqual(json.loads(z.read('inventory.json'))[0]['building'],'A')
