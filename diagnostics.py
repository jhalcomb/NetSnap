"""Shareable collection diagnostics built from selected fields."""
import json
import errno
import re
import zipfile


def failure_reason(exc, stage):
    classes = {cls.__name__ for cls in type(exc).__mro__}
    status = getattr(getattr(exc, 'response', None), 'status_code', None)
    if classes & {'AuthenticationException', 'NetmikoAuthenticationException'} or status == 401:
        return 'Authentication rejected. Check the selected credential profile.'
    if status == 403:
        return 'API access forbidden. Check the account permissions.'
    if classes & {'BadHostKeyException'}:
        return 'SSH host key verification failed.'
    if classes & {'SSLCertVerificationError', 'SSLError'}:
        return 'API TLS verification failed. Check the controller certificate and trust settings.'
    if isinstance(exc, ConnectionRefusedError):
        return 'Connection refused. Check the address and service.'
    if getattr(exc, 'errno', None) in (errno.EHOSTUNREACH, errno.ENETUNREACH):
        return 'Device or network unreachable. Check the route to the management address.'
    if stage == 'command collection' and classes & {'ReadTimeout', 'TimeoutError'}:
        return 'Timed out waiting for command output or the device prompt.'
    if stage.startswith('SSH') and classes & {'NetmikoTimeoutException', 'ReadTimeout'}:
        message = str(exc).lower()
        if 'tcp connection to device failed' in message:
            return 'SSH connection/session initialization failed while opening TCP port 22. Check the management address, reachability, and SSH service.'
        if 'pattern not detected' in message or 'unable to find prompt' in message:
            return 'SSH session initialization could not recognize the device prompt. Check the selected driver and platform.'
    if stage == 'inventory' and 'ConnectionError' in classes:
        return 'Could not connect to the inventory service. Check the controller address and reachability.'
    if classes & {'NetmikoTimeoutException', 'TimeoutError', 'Timeout', 'SSHException'}:
        return ('SSH connection/session initialization failed or timed out. Check reachability, '
                'the SSH banner, and the selected driver.' if stage.startswith('SSH')
                else 'Connection or service timed out.')
    if isinstance(status, int):
        return f'API request failed (HTTP {status}).'
    if stage.startswith('SSH'):
        return 'SSH session failed. Check reachability, the device prompt, and the selected driver.'
    return f'{stage.capitalize()} failed ({type(exc).__name__}).'


def device_result(device, row, elapsed):
    return {
        **{key: row[key] for key in ('hostname', 'ip', 'platform', 'driver', 'status')},
        'source': device.source,
        'detected_os': device.detected_os,
        'role': device.detected_role,
        'elapsed_seconds': round(elapsed, 2),
        'reason': row.get('error') or row.get('reason'),
        'commands': [
            {'command': result.command, 'status': result.status, 'started_at': result.collected_at,
             'reason': result.error}
            for result in device.command_results
        ],
    }


def write_diagnostics(path, summary, devices, profiles):
    secrets = {value for cred in profiles.values() for value in (cred.username, cred.password) if value}
    pattern = re.compile('|'.join(re.escape(value) for value in sorted(secrets, key=len, reverse=True))) if secrets else None

    def redact(value):
        if isinstance(value, str) and pattern:
            return pattern.sub('[redacted]', value)
        if isinstance(value, list):
            return [redact(item) for item in value]
        if isinstance(value, dict):
            return {key: redact(item) for key, item in value.items()}
        return value

    path.mkdir(parents=True, exist_ok=True)
    temporary = path / 'diagnostics.zip.tmp'
    try:
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('run_summary.json', json.dumps(redact(summary), indent=2))
            archive.writestr('device_results.json', json.dumps(redact(devices), indent=2))
        temporary.replace(path / 'diagnostics.zip')
    finally:
        temporary.unlink(missing_ok=True)
