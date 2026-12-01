from orionsdk import SwisClient

from inventory.base import InventoryBase
from models import Device
from platform_detection import DeviceSkipped, detect_platform


class SolarWindsInventory(InventoryBase):

    def __init__(
        self,
        hostname,
        username,
        password,
        verify=False,
    ):
        self.swis = SwisClient(
            hostname,
            username,
            password,
            verify=verify,
        )


    @classmethod
    def from_user_input(
        cls,
        creds):

        hostname = input("SolarWinds Server > ")

        return cls(
            hostname=hostname,
            username=creds.username,
            password=creds.password,
        )

    def get_devices(self):

        query = """
        SELECT
            N.Caption,
            N.IPAddress,
            N.MachineType,
            N.Vendor,
            N.IOSImage,
            N.Description
        FROM Orion.Nodes N
        WHERE N.Vendor LIKE '%Cisco%' OR N.Vendor LIKE '%Palo Alto%'
        """

        rows = self.swis.query(
            query
        )["results"]

        devices = []

        for row in rows:

            device = Device(
                hostname=row["Caption"],
                ip=row["IPAddress"],
                platform=row["MachineType"] or "UNKNOWN",
                os_type=row.get("IOSImage"),
                description=row.get("Description"),
                source="SolarWinds",
            )
            try:
                platform = detect_platform(device)
            except DeviceSkipped:
                continue

            vendor = (row.get("Vendor") or "").casefold()
            if "palo alto" in vendor and platform.os_family == "panos":
                devices.append(device)
            elif "cisco" in vendor and (
                platform.os_family == "asa"
                or (
                    platform.os_family in {"ios", "iosxe", "iosxr", "nxos"}
                    and platform.role in {"router", "switch", "wlc"}
                )
            ):
                devices.append(device)

        return devices
