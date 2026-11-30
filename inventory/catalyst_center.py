from inventory.base import InventoryBase
from dnacentersdk import api

from models import Device


class CatalystCenterInventory(InventoryBase):

    def __init__(
        self,
        url,
        username,
        password,
        verify=False,
    ):
        self.dnac = api.DNACenterAPI(
            username=username,
            password=password,
            base_url=url,
            verify=verify,
        )

    @classmethod
    def from_user_input(
        cls,
        creds,
    ):

        url = input(
            "Catalyst Center URL "
            "[default https://] > "
        ).strip()

        if not url:

            raise ValueError(
                "URL cannot be blank."
            )

        if not url.startswith(
            ("http://", "https://")
        ):
            url = f"https://{url}"

        return cls(
            url=url,
            username=creds.username,
            password=creds.password,
        )


    def get_devices(
        self,
        page_size=500,
        include_interfaces=False,
    ):
        families = [
            "Routers",
            "Switches and Hubs",
            "Wireless Controller",
        ]

        device_objects = []

        for family in families:

            offset = 1

            while True:

                response = (
                    self.dnac.devices.get_device_list(
                        family=family,
                        limit=page_size,
                        offset=offset,
                    )
                )

                page = response.get(
                    "response",
                    []
                )

                if not page:
                    break

                for device in page:

                    device_objects.append(
                        Device(
                            hostname=device.get("hostname", "unknown"),
                            ip=device.get("managementIpAddress"),
                            platform=device.get("platformId", "UNKNOWN"),
                            os_type=device.get("softwareType"),
                            serial=device.get("serialNumber", ""),
                            role=device.get("family"),
                            source="Catalyst Center",
                            inventory_id=device.get("id"),
                            architecture_role=device.get("role"),
                            role_source=device.get("roleSource"),
                        )
                    )

                if len(page) < page_size:
                    break

                offset += page_size


        self.enrich_sites(device_objects)
        if include_interfaces:
            self.enrich_interfaces(device_objects)
        return device_objects

    def enrich_sites(self, devices):
        # Legacy Intent API available in many Catalyst Center versions.
        # Failure is nonfatal and reported explicitly; never guess a building.
        self.warnings = []
        by_id = {d.inventory_id: d for d in devices if d.inventory_id}
        by_ip = {d.ip: d for d in devices if d.ip}
        try:
            offset = 1
            while True:
                result = self.dnac.sites.get_site(offset=offset, limit=100, type='building')
                floors = self.dnac.sites.get_site(offset=offset, limit=100, type='floor').get('response', [])
                buildings = result.get('response', [])
                sites = [dict(s, type='building') for s in buildings] + [dict(s, type='floor') for s in floors]
                for site in sites:
                    if str(site.get('type', '')).lower() not in ('building', 'floor'):
                        continue
                    sid = site.get('id'); path = site.get('siteNameHierarchy') or site.get('nameHierarchy') or site.get('name')
                    if not sid or not path: continue
                    try:
                        start = 1
                        while True:
                            response = self.dnac.sites.get_membership(site_id=sid, offset=start, limit=100)
                            groups = response.get('device', [])
                            members = [m for g in groups for m in g.get('response', [])] if groups and 'response' in groups[0] else groups
                            for m in members:
                                d = by_id.get(m.get('id') or m.get('deviceId')) or by_ip.get(m.get('managementIpAddress'))
                                if not d: continue
                                floor = str(site.get('type')).lower() == 'floor'
                                if d.floor and not floor: continue
                                parts = path.split('/')
                                d.site_path = path
                                d.building = '/'.join(parts[:-1]) if floor else path
                                d.area = '/'.join(parts[:-2]) if floor else '/'.join(parts[:-1])
                                d.floor = path if floor else None
                            if len(members) < 100: break
                            start += len(members)
                    except Exception as e:
                        self.warnings.append(f'Site membership unavailable for {sid}: {type(e).__name__}')
                if len(buildings) < 100 and len(floors) < 100: break
                offset += 100
        except Exception as e:
            self.warnings.append(f'Site hierarchy unavailable: {type(e).__name__}')
        if not any(d.building for d in devices): self.warnings.append('No building assignments retrieved; check controller API compatibility and permissions.')
        for d in devices:
            if self.warnings: d.inventory_warnings = list(self.warnings)

    def enrich_interfaces(self, devices):
        # Per-device Intent API; the SDK method has no pagination arguments.
        # Keep only documented interface fields; numeric speed is retained raw.
        fields=('portName','mediaType','speed','pid','status','adminStatus','portType','interfaceType')
        for d in devices:
            if not d.inventory_id: continue
            try:
                rows=self.dnac.devices.get_interface_info_by_id(device_id=d.inventory_id).get('response',[])
                if not isinstance(rows,list): raise ValueError('Unexpected interface response')
                d.interface_inventory=[{k:r.get(k) for k in fields if r.get(k) is not None} for r in rows if r.get('portName')]
                if not d.interface_inventory: d.inventory_warnings.append('No named interfaces returned by Catalyst Center')
            except Exception as exc:
                d.inventory_warnings=list(d.inventory_warnings)+['Interface API unavailable: '+type(exc).__name__]
