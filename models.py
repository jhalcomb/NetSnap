from dataclasses import dataclass, field

@dataclass
class CommandResult:
    command: str
    output: str
    status: str = "success"
    collected_at: str | None = None
    error: str | None = None


@dataclass
class Device:
    hostname: str
    ip: str | None
    platform: str
    os_type: str | None = None

    serial: str | None = None
    role: str | None = None
    source: str = ""
    description: str | None = None

    # Populated after centralized platform classification.
    detected_os: str | None = None
    detected_role: str | None = None
    netmiko_driver: str | None = None

    inventory_id: str | None = None
    site_path: str | None = None
    building: str | None = None
    area: str | None = None
    floor: str | None = None
    architecture_role: str | None = None
    role_source: str | None = None
    credential_profile: str | None = None
    interface_inventory: list[dict] = field(default_factory=list)
    inventory_warnings: list[str] = field(default_factory=list)
    collection_status: str = "pending"
    command_results: list[CommandResult] = field(
        default_factory=list
    )


@dataclass
class Credentials:
    username: str
    password: str