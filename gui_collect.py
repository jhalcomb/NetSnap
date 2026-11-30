from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import re
from models import CommandResult
from platform_detection import detect_platform, DeviceSkipped
from topology_profiles import commands_for
from report_builder.html import create_device_html, create_toc
from snapshot import write_snapshot

BAD=re.compile(r'%\s*(?:Invalid input|Incomplete command|Ambiguous command|Authorization failed|Unrecognized command)|^\s*(?:Invalid syntax|Unknown command|Permission denied)',re.I|re.M)

def connect(device, creds, strict=True):
    from netmiko import ConnectHandler
    info=detect_platform(device)
    return ConnectHandler(device_type=info.netmiko_type,host=device.ip,username=creds.username,password=creds.password,ssh_strict=strict,system_host_keys=True,fast_cli=False,conn_timeout=10,auth_timeout=10,banner_timeout=10)

def test_device(device, creds, strict=True):
    with connect(device,creds,strict): pass

def collect_one(d, creds, mode, strict):
    try:
        info=detect_platform(d); d.detected_os=info.os_family; d.detected_role=info.role; d.netmiko_driver=info.netmiko_type
        with connect(d,creds,strict) as conn:
            for cmd in commands_for(info,mode):
                now=datetime.now(timezone.utc).isoformat()
                try:
                    out=conn.send_command(cmd,read_timeout=60)
                    d.command_results.append(CommandResult(cmd,out,'error' if BAD.search(out) else 'success',now))
                except Exception as e:
                    d.command_results.append(CommandResult(cmd,'','error',now,type(e).__name__))
        d.collection_status='partial' if any(c.status!='success' for c in d.command_results) else 'success'
    except DeviceSkipped: d.collection_status='skipped'
    except Exception as e: d.collection_status='failed'; return type(e).__name__
    return d.collection_status

def run_collection(devices, credentials, mode, strict, path, progress):
    path.mkdir(parents=True,exist_ok=False)
    ok=[]; failed=[]; skipped=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures={pool.submit(collect_one,d,credentials[d.credential_profile],mode,strict):d for d in devices}
        for f in as_completed(futures):
            d=futures[f]; result=f.result()
            row={'hostname':d.hostname,'ip':d.ip,'platform':d.platform}
            if d.collection_status in ('success','partial'):
                row['filename']=create_device_html(d,path); ok.append(row)
            elif d.collection_status=='skipped': skipped.append(dict(row,reason='Unsupported or excluded platform'))
            else: failed.append(dict(row,error=result))
            progress(len(ok)+len(failed)+len(skipped),len(devices))
    create_toc(path,ok,failed,skipped,len(devices),len(devices))
    write_snapshot(path/'snapshot.zip',devices,{'successful':ok,'failed':failed,'skipped':skipped,'warnings':list(dict.fromkeys(w for d in devices for w in d.inventory_warnings)), 'media_collection': [{'ip':d.ip,'interface_api_records':len(d.interface_inventory),'commands':[{'command':c.command,'status':c.status,'error':c.error} for c in d.command_results if 'interface' in c.command or 'inventory' in c.command]} for d in devices]}, kind='media' if mode=='media' else 'full')
