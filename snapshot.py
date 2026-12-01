"""Versioned interchange. No credential objects are serialized."""
import json, zipfile
from datetime import datetime, timezone
from dataclasses import asdict

EXPORT_FILENAMES = {
    'l2': 'NetMapExportL2.zip',
    'l3': 'NetMapExportL3.zip',
    'full': 'NetMapExportFull.zip',
    'metadata': 'NetMapMetadata.zip',
    'media': 'NetMapExportMedia.zip',
}

def write_snapshot(path, devices, report=None, kind="full", profile=None):
    records=[]
    for i,d in enumerate(devices):
        data=asdict(d); data.pop('credential_profile',None)
        records.append(data)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',json.dumps({'schema':'netsnap.snapshot','version':1,'kind':kind,'profile':profile,'created_at':datetime.now(timezone.utc).isoformat(),'device_count':len(records)},indent=2))
        z.writestr('inventory.json',json.dumps(records,indent=2))
        z.writestr('collection_report.json',json.dumps(report or {},indent=2,default=str))
    return path
