import unittest,sys,types
from pathlib import Path
from unittest.mock import patch
from models import Device
from platform_detection import detect_platform
from topology_profiles import commands_for
class V03(unittest.TestCase):
    def test_media_profile(self):
        info=detect_platform(Device('SW','192.0.2.1','C9300',os_type='iosxe',role='switch'))
        cmds=commands_for(info,'media');self.assertIn('show interfaces transceiver detail',cmds);self.assertIn('show interfaces status',cmds);self.assertNotIn('show running-config',cmds);self.assertIn('show interfaces transceiver',commands_for(info,'l2'))
    def test_interface_api(self):
        with patch.dict(sys.modules,{'dnacentersdk':types.SimpleNamespace(api=None)}):
            from inventory.catalyst_center import CatalystCenterInventory
            c=CatalystCenterInventory.__new__(CatalystCenterInventory)
            c.dnac=types.SimpleNamespace(devices=types.SimpleNamespace(get_interface_info_by_id=lambda device_id:{'response':[{'portName':'Te1/0/1','mediaType':'10GBase-SR','speed':'10G','pid':'SFP-10G-SR','other':'discard'}]}))
            d=Device('SW','192.0.2.1','C9300',inventory_id='abc');c.enrich_interfaces([d]);self.assertEqual(d.interface_inventory[0]['pid'],'SFP-10G-SR');self.assertNotIn('other',d.interface_inventory[0]);self.assertFalse(d.inventory_warnings)
    def test_tls_ui(self):
        text=Path('templates/index.html').read_text();self.assertIn('id="verify" type="checkbox">',text);self.assertNotIn('id="verify" type="checkbox" checked',text);self.assertIn('interception of API credentials',text)
