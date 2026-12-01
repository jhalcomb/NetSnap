# NetSnap

NetSnap is a Python-based network data collection and reporting tool that retrieves device inventories from various sources, connects to devices over SSH, collects operational data, and generates browsable HTML reports.

## Features

- Multiple inventory providers
  - Cisco Catalyst Center
  - SolarWinds Orion
  - Additional providers can be added through the inventory framework

- SSH data collection
  - Concurrent device processing
  - Netmiko-based command execution
  - Platform-aware device handling

- HTML reporting
  - Searchable index page
  - Per-device report pages
  - Collapsible command output sections
  - Collection progress tracking
  - Successful, failed, and skipped device reporting

- Error handling
  - Authentication failures
  - Connection timeouts
  - Missing management IPs
  - Partial report generation if collection is interrupted

## Project Structure

```text
NetSnap/

inventory/
├── base.py
├── catalyst_center.py
└── solarwinds.py

report_builder/
└── html.py

html_templates/
├── device.html
└── toc.html

SCRIPT_OUTPUTS/
└── YYYY-MM-DD_HH-MM-SS/

main.py
helpers.py
models.py
```

## Requirements

- Python 3.11+
- Netmiko
- Cisco DNAC SDK (optional)
- Orion SDK (optional)
- Jinja2

Install dependencies:

```bash
pip install -r requirements.txt
```

## Inventory Providers

### Catalyst Center

Supports collecting inventories directly from Cisco Catalyst Center.

Example:

```text
Inventory Sources
-----------------
1. Catalyst Center
2. SolarWinds
```

When selected:

```text
Catalyst Center URL [default https://] >
```

### SolarWinds

Supports collecting inventories from SolarWinds Orion through SWIS.

Example:

```text
SolarWinds Server >
```

## Running NetSnap

```bash
python main.py
```

Example:

```text
SSH Username >
SSH Password >

Inventory Sources
-----------------
1. Catalyst Center
2. SolarWinds

Select inventory source >
```

Inventory credentials can optionally be different from SSH credentials.

## Platform detection

NetSnap centralizes platform detection in `platform_detection.py`. Every inventory
provider populates the `Device` model with the available platform, software,
and role metadata. `detect_platform(device)` returns:

- `os_family`: `ios`, `iosxe`, `nxos`, `iosxr`, `asa`, or `ftd`
- `netmiko_type`: SSH driver chosen **only** by the OS
- `role`: `router`, `switch`, `firewall`, or `unknown`, chosen from the inventory role,
  otherwise a conservative model-name heuristic
- `command_profile`: the OS-specific YAML file

Commands are defined under `commands:` (always collected) and optional
`role_commands.router:` / `role_commands.switch:` groups in the same YAML file.
When role is unknown, NetSnap still runs common commands such as `show ip route`.
Detected OS, role, and driver are also shown in each device HTML report.
Missing OS information is classified as Skipped (unsupported) rather than
assuming a potentially incorrect driver. An inventory's category is preferred over role guesses from the model.

Catalyst Center supplies `family`, `softwareType`, and `platformId`. SolarWinds
supplies `MachineType`, `IOSImage`, and `Description`; a model heuristic can fill
in router/switch when no explicit role is provided. Hardware series can be
ambiguous, so adjust the model rules or provide a trusted role when necessary.

Tests (no network connection required):

```bash
python -m unittest discover -s tests -v
```

## Generated Reports

Reports are written to:

```text
SCRIPT_OUTPUTS/
└── YYYY-MM-DD_HH-MM-SS/
```

Each report directory contains:

```text
index.html
Switch01_abcd123456.html
Switch02_123456abcd.html
Router01_abcdef1234.html
```

Open:

```text
index.html
```

to browse the report set.

## Failed and Skipped Devices

NetSnap tracks attempted-but-failed devices separately from inventory records
that are intentionally excluded or have unsupported platforms.

Examples:

- Authentication failed
- Connection timeout
- Missing management IP
- Unexpected exceptions

## Adding Inventory Sources

Implement the inventory interface:

```python
from inventory.base import InventoryBase

class MyInventory(InventoryBase):

    def get_devices(self):
        ...
```

Return a list of `Device` objects:

```python
Device(
    hostname="Switch01",
    ip="10.1.1.1",
    platform="C9300",
)
```

Register the provider in:

```python
INVENTORY_PROVIDERS
```

inside `main.py`.

## Roadmap

Possible enhancements:

- CSV inventory provider
- NetBox inventory provider
- Nautobot inventory provider
- JSON exports
- Parsed command output summaries
- Device health dashboards
- Configuration collection modules
- Additional SSH and API collectors

## License

MIT License

## ASA/FTD and Skipped devices

The central platform detector supports `asa` (`cisco_asa`) and `ftd`
(`cisco_ftd`) using separate read-only YAML command profiles:

- `command_profiles/cisco_asa.yaml` — `show version`, `show interface ip brief`,
  `show route`, `show failover`.
- `command_profiles/cisco_ftd.yaml` — `show version`, `show network`,
  `show managers`, `show time` from **FTD's top-level CLI**.

**Important:** A Firepower 1010/2130 model alone does not tell you whether
ASA or FTD software is installed. `platform_detection.FIREPOWER_DEFAULT_OS`
is set to `"ftd"` for convenience with SolarWinds records that provide only
`MachineType`. If that assumption is unsafe in your inventory, change it to
`None` to skip ambiguous hardware. Explicit `os_type="ASA"` or `"FTD"`
from the inventory overrides the hardware fallback. For ASA-imaged
Firepower hardware, supply the explicit OS to avoid a wrong Netmiko driver.

Skipped inventory records are listed **in orange at the bottom of the report**
with hostname, IP, platform, and reason. Deliberately excluded categories:
UCS, CUCM/Call Manager, VG/voice gateways, APIC, MCU; other unknown platforms
are also skipped instead of reported as SSH failures. A detected supported
platform that fails SSH/authentication/command collection is **Failed**.

Each successful report filename includes a stable hash of its hostname/IP/source,
so two devices that share a hostname do not overwrite each other's HTML files.

After collection, totals are: `successful + failed + skipped = processed`.

Run offline tests with `python -m unittest discover -s tests -v`.

## Flask GUI (initial release)
Use Python 3.10+ in a virtual environment, install `requirements.txt`, run `python webapp.py`, and open http://127.0.0.1:5050. The old `python main.py` CLI remains available. Create named profiles, assign API and default SSH profiles separately, set optional platform overrides, select sources, test each source, then test SSH against a representative device. Tests are optional and do not guarantee command authorization. CSV/manual inventory uses columns `hostname,ip,platform,os_type,role,credential_profile`; only the first three are required. Use an explicit management IP for every row. CSV profile overrides take priority; then OS/role, source default, global default. Duplicate IPs use the first source, with conflicting credential mappings rejected. FMC inventory may report hostnames or NAT addresses rather than reachable management IPs; supply corrected CSV entries. Catalyst Center, SolarWinds and FMC live integrations require validation against your versions. ACI APIC collection is not included yet. GUI TLS and SSH host-key verification default to on; populate known_hosts before testing. The legacy CLI retains its original connection settings. GUI runs one collection at a time with five SSH workers; do not expose this unauthenticated local tool on a shared interface. Credentials are transient in browser fields and process memory, not persisted by the application. Clear fields or close the browser when done. Reports may contain sensitive operational data; restrict access to SCRIPT_OUTPUTS. No automatic credential retries or recursive subnet crawl. L2/L3/full profiles supplement legacy commands; unsupported commands are reported individually. The legacy CLI does not use the new profiles or per-command status handling. The snapshot ZIP uses `manifest.json`, `inventory.json` (device records with raw command results), and `collection_report.json`; version 1. NetMapper reads this format. GUI job links are session-bound and reset on restart; reports remain on disk. Run offline tests with `python -m unittest discover -s tests`. Live SSH/API and Flask browser tests were not performed in the build environment.

## v0.2
Choose Metadata only to retrieve inventory and site/role metadata without device SSH. Download the ZIP and merge into an existing NetMapper project. API credentials are still required for controller inventory. Catalyst Center uses the legacy Get Site and Get Membership APIs; compatibility depends on controller/SDK version and permissions. Missing assignments are reported in job warnings, not guessed. CSV supports optional building, area, floor and architecture_role columns. Snapshots retain schema version 1 with optional metadata fields and manifest kind. No live controller validation performed.

## GUI v0.3 — interface/media collection
Run `python webapp.py` at http://127.0.0.1:5050. Existing requirements and snapshot schema v1 are unchanged. API TLS verification is unchecked in the GUI by default at the operator's request; **enable it on controllers with trusted certificates**. Disabled certificate verification permits credential interception on an untrusted network. SSH host-key verification is separate and remains enabled by default. Omitted verification values sent directly to the backend retain the secure default.

Use **Layer 2 discovery** for a fresh NetMapper topology. **Interface and media only** collects operational interface/inventory commands without a complete neighbor/routing collection; use its snapshot to enrich an existing NetMapper project, not to replace a complete topology. The L2 profile includes additional transceiver output on supported switches. Collection success/failed-command evidence is retained in the ZIP. Optionally check **Collect Catalyst Center interface inventory** to request each DNA-managed device's interfaces via the documented `get_interface_info_by_id(device_id=...)` SDK method. API results retain portName, mediaType, speed, PID and status information as supplied by the controller. API failures are warnings and do not abort SSH collection. No interface speed unit is guessed from a numeric controller field. Actual controller support and completeness depend on API/SDK release and authorization; no live controller was available for testing. The standard legacy CLI is retained; the new profiles are exposed in the Flask GUI.

### v0.3.1 diagnostic patch
The SSH test now runs `show version` through the same collection helper. Defaults: one SSH worker, 30-second connection/auth/banner timeouts, 120-second command timeout. Review processed versus successful/partial/failed/skipped counts and the first 20 failure messages; complete failure details are in collection_report.json. HTML reports are also available as reports.zip. Test one CSV device before increasing concurrency. No live SSH validation was performed for this patch.

### v0.3.2 maintenance
SSH host-key verification is unchecked by default in the GUI; enable it for trusted hosts to prevent credential interception. Status polling retries transient errors with capped backoff, and reloading the workspace reconnects to the latest job in the same session while the server remains running. Reports remain in SCRIPT_OUTPUTS after a server restart. No changes to collection profiles.

## Release notes

- The Layer 2 collection reports unsupported or inactive StackWise Virtual as
  “Feature Not Running on this device.” These results are marked not applicable
  and do not count toward partial collection. SSH, authorization, and command
  timeouts still count as failures.
- The Catalyst Center inventory option has a yellow recommendation star.
- Legacy SSH compatibility pins Paramiko to 2.11.0 and Netmiko to 4.6.0,
  with cryptography below 48 for Paramiko's TripleDES import.
  Reinstall the requirements in the NetSnap environment before testing legacy
  devices. After SHA-1-only devices are retired or upgraded, remove the
  compatibility pins and validate Paramiko 3.x or newer with the remaining
  inventory. The pin is a compatibility measure. Confirm SSH negotiation
  failures on affected devices before attributing them to legacy algorithms.
