"""Local, single-operator NetSnap GUI. No persisted credentials."""
import csv, io, ipaddress, secrets, threading, uuid
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, render_template, request, jsonify, send_from_directory, abort, session
from models import Device, Credentials
from platform_detection import detect_platform, DeviceSkipped
from gui_collect import run_collection, test_device

app=Flask(__name__); app.secret_key=secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=8*1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict')
ROOT=Path(__file__).resolve().parent/'SCRIPT_OUTPUTS'; JOBS={}; LOCK=threading.Lock()

def parse_profiles(data):
    out={}
    for p in data.get('profiles',[]):
        name=p['name'].strip()
        if not name or name in out or not p['username'] or not p['password']: raise ValueError('Profile names must be unique; username and password required.')
        out[name]=Credentials(p['username'],p['password'])
    return out

def https_url(value):
    u=urlparse(value if '://' in value else 'https://'+value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/'): raise ValueError('Use an HTTPS base URL without credentials or path.')
    return u.geturl().rstrip('/')

def fmc_devices(url, cred, verify):
    import requests
    with requests.Session() as s:
        r=s.post(url+'/api/fmc_platform/v1/auth/generatetoken',auth=(cred.username,cred.password),verify=verify,timeout=20); r.raise_for_status()
        s.headers['X-auth-access-token']=r.headers['X-auth-access-token']
        import json
        domains=json.loads(r.headers.get('DOMAINS','[]'))
        if not domains: domains=[{'uuid':r.headers['DOMAIN_UUID']}]
        out=[]
        for domain in domains:
            offset=0
            while True:
                r=s.get(url+f"/api/fmc_config/v1/domain/{domain['uuid']}/devices/devicerecords",params={'expanded':'true','limit':100,'offset':offset},verify=verify,timeout=20); r.raise_for_status(); body=r.json(); items=body.get('items',[])
                for x in items: out.append(Device(x.get('name','unknown'),x.get('hostName'),x.get('model','FTD'),os_type='ftd',role='firewall',source='FMC'))
                if not body.get('paging',{}).get('next') or not items: break
                offset+=len(items)
        return out

def inventory(source, profiles, verify):
    kind=source['kind']
    if kind in ('csv','manual'):
        reader=csv.DictReader(io.StringIO(source.get('csv','').lstrip('\ufeff')))
        if not {'hostname','ip','platform'} <= set(reader.fieldnames or []): raise ValueError('CSV requires hostname,ip,platform columns.')
        return [Device((r.get('hostname') or '').strip(),(r.get('ip') or '').strip(),(r.get('platform') or '').strip(),os_type=r.get('os_type') or None,role=r.get('role') or None,architecture_role=r.get('architecture_role') or r.get('role') or None,building=r.get('building') or r.get('location') or None,area=r.get('area') or None,floor=r.get('floor') or None,source=kind,credential_profile=r.get('credential_profile') or None) for r in reader if any(r.values())]
    cred=profiles[source['api']]; url=https_url(source['url'])
    if kind=='dna':
        from inventory.catalyst_center import CatalystCenterInventory
        return CatalystCenterInventory(url,cred.username,cred.password,verify=verify).get_devices(include_interfaces=source.get("dna_interfaces",False))
    if kind=='solarwinds':
        from inventory.solarwinds import SolarWindsInventory
        return SolarWindsInventory(urlparse(url).hostname,cred.username,cred.password,verify=verify).get_devices()
    if kind=='fmc': return fmc_devices(url,cred,verify)
    raise ValueError('Unknown source')

def assign(d, source, data, profiles):
    try: info=detect_platform(d); os_family=info.os_family; role=info.role
    except DeviceSkipped: os_family=role='unknown'
    name=d.credential_profile or data.get('overrides',{}).get(os_family) or data.get('overrides',{}).get(role) or source.get('device') or data.get('default')
    if name not in profiles: raise ValueError('Missing or unknown device credential profile.')
    d.credential_profile=name
    return d

def discover(data,profiles):
    devices={}; warnings=[]
    for source in data['sources']:
        for d in inventory(dict(source, dna_interfaces=data.get('dna_interfaces',False)),profiles,data.get('verify',True)):
            if not d.ip: warnings.append(f'{d.hostname}: missing management address'); continue
            try: d.ip=str(ipaddress.ip_address(d.ip))
            except ValueError: warnings.append(f'{d.hostname}: management address is not an IP; supply CSV IP'); continue
            if data.get("mode") != "metadata": assign(d,source,data,profiles)
            warnings.extend(getattr(d,"inventory_warnings",[]))
            if d.ip in devices:
                old=devices[d.ip]
                if old.credential_profile!=d.credential_profile: raise ValueError(f'Conflicting credentials for duplicate IP {d.ip}; correct mappings.')
                
                for field in ('inventory_id','site_path','building','area','floor','architecture_role','role_source','serial','interface_inventory'):
                    if not getattr(old,field): setattr(old,field,getattr(d,field))
                warnings.append(f'{d.ip}: duplicate inventory entry; missing metadata enriched'); continue
            devices[d.ip]=d
    if not devices: raise ValueError('No usable devices found.')
    return list(devices.values()),list(dict.fromkeys(warnings))

@app.get('/')
def index():
    session.setdefault('token',secrets.token_urlsafe(32)); return render_template('index.html',token=session['token'])

@app.before_request
def protect():
    if request.method=='POST' and (not session.get('token') or request.headers.get('X-CSRF-Token')!=session['token']): abort(403)

@app.after_request
def headers(resp):
    resp.headers['Cache-Control']='no-store'; resp.headers['X-Content-Type-Options']='nosniff'; resp.headers['X-Frame-Options']='DENY'; return resp

@app.post('/api/test-source')
def source_test():
    try:
        data=request.json; p=parse_profiles(data); rows=inventory(data['source'],p,data.get('verify',True)); return jsonify(ok=True,message=f'Inventory read successful: {len(rows)} records')
    except Exception as e: return jsonify(ok=False,message=str(e) if type(e) is ValueError else type(e).__name__),400

@app.post('/api/test-device')
def device_test():
    try:
        data=request.json; p=parse_profiles(data); d=Device('test',str(ipaddress.ip_address(data['ip'])),data['platform'],os_type=data.get('os_type')); result=test_device(d,p[data['profile']],data.get('strict',False),*timeouts(data)); return jsonify(ok=d.collection_status=='success',message=f'{d.ip} | {d.netmiko_driver} | {d.collection_status}: '+('SSH and show version successful' if d.collection_status=='success' else result))
    except Exception as e: return jsonify(ok=False,message=type(e).__name__),400

def timeouts(data):
    return (max(5,min(120,int(data.get('timeout',30)))),max(10,min(600,int(data.get('read_timeout',120)))))

@app.post('/api/collect')
def start():
    try:
        data=request.json; p=parse_profiles(data); mode=data['mode']
        if mode not in ('standard','l2','l3','full','metadata','media'): raise ValueError('Invalid collection mode.')
        if not data.get('sources'): raise ValueError('Select at least one source.')
        jid=uuid.uuid4().hex
        with LOCK:
            if any(j['state'] in ('inventory','collecting') for j in JOBS.values()): raise ValueError('A collection is already running.')
            JOBS[jid]={'owner':session['token'],'state':'inventory','done':0,'total':0,'warnings':[]}
        def worker():
            j=JOBS[jid]
            try:
                devices,warnings=discover(data,p); j.update(state='collecting',total=len(devices),warnings=warnings)
                def progress(done,total,successful,partial,failed,skipped): j.update(done=done,total=total,successful=successful,partial=partial,failed=failed,skipped=skipped)
                if mode=='metadata':
                    from snapshot import write_snapshot
                    path=ROOT/jid; path.mkdir(parents=True,exist_ok=False)
                    write_snapshot(path/'snapshot.zip',devices,{'warnings':warnings},kind='metadata',profile=mode); j.update(done=len(devices),metadata=True)
                else: j.update(run_collection(devices,p,mode,data.get('strict',False),ROOT/jid,progress,max(1,min(20,int(data.get('workers',1)))),*timeouts(data)))
                if mode!='metadata' and not (j.get('successful',0) or j.get('partial',0)):
                    j['warnings'].append('No successful SSH collection. Snapshot is not a usable physical topology.')
                j['state']='complete'
            except Exception as e: j.update(state='failed',error=str(e) if type(e) is ValueError else type(e).__name__)
            finally: p.clear(); data.clear()
        threading.Thread(target=worker,daemon=True).start(); return jsonify(ok=True,id=jid)
    except Exception as e: return jsonify(ok=False,message=str(e) if type(e) is ValueError else type(e).__name__),400

def owned(jid):
    j=JOBS.get(jid)
    if not j or j['owner']!=session.get('token'): abort(404)
    return j

@app.get('/api/jobs/<jid>')
def status(jid):
    # Copy the live dictionary before iterating: worker updates it concurrently.
    state=owned(jid).copy()
    state.pop('owner',None)
    return jsonify(state)

@app.get('/api/jobs/latest')
def latest_job():
    owner=session.get('token')
    with LOCK:
        ids=[jid for jid,j in JOBS.items() if owner and j['owner']==owner]
    return jsonify(id=ids[-1] if ids else None)

@app.get('/reports/<jid>/<path:name>')
def report(jid,name):
    if owned(jid)['state']!='complete': abort(404)
    return send_from_directory(ROOT/jid,name,as_attachment=name.endswith('.zip'))

if __name__=='__main__': app.run(host='127.0.0.1',port=5050,debug=False,threaded=True)
