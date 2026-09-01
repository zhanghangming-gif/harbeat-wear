# D-Bus signatures intentionally use string-literal annotations. dbus-next
# reads them at class creation time; they are not Python forward references.
# ruff: noqa: F821

from dbus_next.errors import DBusError
from dbus_next.service import ServiceInterface, method

from flow_wear_gateway.protocol.ble_v1 import FLOW_SERVICE_UUID


class NoInputNoOutputAgent(ServiceInterface):
    """Just Works agent limited to one selected Wrist and Flow Service."""

    def __init__(self, allowed_device_path: str) -> None:
        super().__init__("org.bluez.Agent1")
        self.allowed_device_path = allowed_device_path

    def _authorize_device(self, device: str) -> None:
        if device != self.allowed_device_path:
            raise DBusError("org.bluez.Error.Rejected", "device outside pairing window")

    @method()
    def Release(self):
        return None

    @method()
    def Cancel(self):
        return None

    @method()
    def RequestAuthorization(self, device: "o"):
        self._authorize_device(str(device))

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):
        del passkey
        self._authorize_device(str(device))

    @method()
    def AuthorizeService(self, device: "o", uuid: "s"):
        self._authorize_device(str(device))
        if str(uuid).lower() != FLOW_SERVICE_UUID:
            raise DBusError("org.bluez.Error.Rejected", "service not authorized")
