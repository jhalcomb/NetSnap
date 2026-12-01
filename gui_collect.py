from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import re
import zipfile
import time
from models import CommandResult
from platform_detection import detect_platform, DeviceSkipped
from topology_profiles import commands_for
from report_builder.html import create_device_html, create_toc
from snapshot import EXPORT_FILENAMES, write_snapshot
from diagnostics import device_result, failure_reason

UNSUPPORTED_MESSAGE = 'Command not supported or feature not running on this device.'
UNSUPPORTED_COMMAND = re.compile(
    r'^\s*%?\s*(?:Invalid input|Invalid syntax|Unrecognized command|Unknown command|'
    r'(?:This )?Command (?:is )?not supported)\b', re.I | re.M
)
INACTIVE_STACKWISE = re.compile(
    r'^\s*%?\s*StackWise[ -]Virtual (?:is )?not (?:supported|enabled|configured|running)\b',
    re.I | re.M
)
PERMISSION_ERROR = re.compile(r'^\s*%?\s*(?:Authorization failed|Permission denied)\b', re.I | re.M)
SYNTAX_ERROR = re.compile(r'^\s*%?\s*(?:Incomplete command|Ambiguous command)\b', re.I | re.M)

def connect(device, creds, strict=True, timeout=30):
    from netmiko import ConnectHandler
    info=detect_platform(device)
    return ConnectHandler(device_type=info.netmiko_type,host=device.ip,username=creds.username,password=creds.password,ssh_strict=strict,system_host_keys=True,fast_cli=False,conn_timeout=timeout,auth_timeout=timeout,banner_timeout=timeout)

def test_device(device, creds, strict=True, timeout=30, read_timeout=120):
    return collect_one(device, creds, 'probe', strict, timeout, read_timeout)

def collect_one(d, creds, mode, strict, timeout=30, read_timeout=120):
    stage='platform detection'; started=time.monotonic()
    try:
        info=detect_platform(d); d.detected_os=info.os_family; d.detected_role=info.role; d.netmiko_driver=info.netmiko_type
        stage='SSH connection/session initialization'
        with connect(d,creds,strict,timeout) as conn:
            stage='command collection'
            cmds=['show version'] if mode=='probe' else commands_for(info,mode)
            for cmd in cmds:
                now=datetime.now(timezone.utc).isoformat()
                try:
                    out=conn.send_command(cmd,read_timeout=read_timeout)
                    if PERMISSION_ERROR.search(out):
                        result = CommandResult(cmd, out, 'error', now, 'Command authorization failed.')
                    elif SYNTAX_ERROR.search(out):
                        result = CommandResult(cmd, UNSUPPORTED_MESSAGE, 'error', now, UNSUPPORTED_MESSAGE)
                    elif UNSUPPORTED_COMMAND.search(out) or (
                        cmd == 'show stackwise-virtual' and INACTIVE_STACKWISE.search(out)
                    ):
                        result = CommandResult(cmd, UNSUPPORTED_MESSAGE, 'not_applicable', now, UNSUPPORTED_MESSAGE)
                    else:
                        result = CommandResult(cmd, out, 'success', now)
                    d.command_results.append(result)
                except Exception as e:
                    d.command_results.append(CommandResult(cmd,'','error',now,failure_reason(e, stage)))
            stage='SSH disconnect'
        if any(c.status == 'success' for c in d.command_results):
            d.collection_status = 'partial' if any(c.status == 'error' for c in d.command_results) else 'success'
        else:
            d.collection_status = 'failed'
        if d.collection_status=='failed': return 'No successful commands: '+ '; '.join(c.command+': '+(c.error or 'CLI rejected command') for c in d.command_results)[:1500]
    except DeviceSkipped as e: d.collection_status='skipped'; return str(e)
    except Exception as e:
        d.collection_status='partial' if any(c.status=='success' for c in d.command_results) else 'failed'
        return f'{stage} after {time.monotonic()-started:.1f}s: {failure_reason(e, stage)}'
    return d.collection_status

def run_collection(devices, credentials, mode, strict, path, progress, workers=1, timeout=30, read_timeout=120, diagnostics=None):
    path.mkdir(parents=True,exist_ok=False)
    ok=[]; failed=[]; skipped=[]; partial=[]
    def collect_timed(device):
        started = time.monotonic()
        result = collect_one(device, credentials[device.credential_profile], mode, strict, timeout, read_timeout)
        return result, time.monotonic() - started

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(collect_timed,d):d for d in devices}
        for f in as_completed(futures):
            d=futures[f]; result, elapsed=f.result()
            row={'hostname':d.hostname,'ip':d.ip,'platform':d.platform,'driver':d.netmiko_driver,'status':d.collection_status}
            if d.collection_status in ('failed', 'skipped') or (d.collection_status == 'partial' and result != 'partial'):
                row['reason'] = result
            if diagnostics is not None:
                diagnostics.append(device_result(d, row, elapsed))
            if d.collection_status in ('success','partial'):
                row['filename']=create_device_html(d,path); ok.append(row)
                if d.collection_status=='partial': partial.append(row)
            elif d.collection_status=='failed':
                row['filename']=create_device_html(d,path); failed.append(dict(row,error=result))
            elif d.collection_status=='skipped': skipped.append(row)
            else: failed.append(dict(row,error=result))
            progress(len(ok)+len(failed)+len(skipped),len(devices),len(ok)-len(partial),len(partial),len(failed),len(skipped))
    create_toc(path,ok,failed,skipped,len(devices),len(devices))
    write_snapshot(path/EXPORT_FILENAMES[mode],devices,{'successful':[r for r in ok if r['status']=='success'],'partial':partial,'failed':failed,'skipped':skipped,'warnings':list(dict.fromkeys(w for d in devices for w in d.inventory_warnings)), 'media_collection': [{'ip':d.ip,'interface_api_records':len(d.interface_inventory),'commands':[{'command':c.command,'status':c.status,'error':c.error} for c in d.command_results if 'interface' in c.command or 'inventory' in c.command]} for d in devices]}, kind='media' if mode=='media' else 'full', profile=mode)
    with zipfile.ZipFile(path/'reports.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(path.glob('*.html')): z.write(f,f.name)
    return {'failure_details':failed[:20]}
