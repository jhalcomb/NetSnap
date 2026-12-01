from command_profiles import load_profile

L2 = {
 'cisco_ios': ['show cdp neighbors detail','show lldp neighbors detail','show interfaces description','show interfaces'],
 'cisco_nexus': ['show cdp neighbors detail','show lldp neighbors detail','show interface description','show interface transceiver details','show interface trunk','show port-channel summary','show spanning-tree root'],
 'cisco_asa': ['show interface','show failover'],
 'cisco_ftd': ['show interface ip brief','show interface'],
 'paloalto_panos': ['show interface all','show lldp neighbors all','show lacp aggregate-ethernet all','show high-availability state'],
 'cisco_iosxr': ['show lldp neighbors detail','show interfaces description','show bundle brief'],
}
L3 = {
    'cisco_ios': ['show vrf', 'show ip route', 'show ip arp', 'show ip ospf neighbor', 'show ip eigrp neighbors', 'show ip bgp summary', 'show standby brief', 'show vrrp brief'],
    'cisco_nexus': ['show vrf', 'show ip route', 'show ip ospf neighbors', 'show bgp ipv4 unicast summary'],
    'cisco_asa': ['show route'],
    'paloalto_panos': ['show routing route', 'show routing protocol bgp summary'],
    'cisco_iosxr': ['show route', 'show ospf neighbor', 'show bgp summary'],
    'cisco_ftd': [
        'show interface ip brief', 'show route', 'show arp',
        'show bgp summary', 'show eigrp neighbors', 'show ospf neighbor',
    ],
}

def commands_for(info, mode):
    if mode=='media':
        return {'cisco_ios':['show inventory','show interfaces','show interfaces status','show interfaces transceiver','show interfaces transceiver detail'], 'cisco_nexus':['show inventory','show interface','show interface status','show interface transceiver details'], 'cisco_asa':['show interface','show inventory'], 'cisco_ftd':['show network'], 'paloalto_panos':['show interface all'], 'cisco_iosxr':['show interfaces','show inventory']}.get(info.command_profile, ['show version'])
    if mode not in ('l2','l3','full'): raise ValueError('Invalid collection profile')
    base=load_profile(info.command_profile, info.role)
    extra=[]
    if mode in ('l2','full'):
        extra+=L2.get(info.command_profile,[])
        if info.command_profile=='cisco_ios' and info.role=='switch':
            extra+=['show interfaces status','show interfaces trunk','show etherchannel summary','show vlan brief','show spanning-tree summary','show spanning-tree root','show switch','show stackwise-virtual','show interfaces transceiver detail','show interfaces transceiver']
        if info.command_profile == 'cisco_ios' and info.role == 'router':
            extra.append('show etherchannel summary')
        if info.role=='wlc': extra+=['show redundancy','show etherchannel summary']
    if mode in ('l3','full'): extra+=L3.get(info.command_profile,[])
    return list(dict.fromkeys(base+extra))
