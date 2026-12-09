import logging
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorDeviceClass,
)
from homeassistant.const import CONF_HOST
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, is_vss_device_connected
from .entity import VisionectEntity
from .recovery_eco import resolve_expected_dashboard_url
from .url_push import get_configured_url_from_coordinator, urls_equivalent

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Visionect Joan binary sensors."""
    # POPRAWKA: Pobieramy słownik, a z niego koordynator
    data = hass.data[DOMAIN][entry.entry_id]
    device_coordinators = data.get("device_coordinators", {})
    coordinator = data.get("coordinator")
    
    entities = []
    if coordinator is not None:
        entities.append(VssSleepManagerBinarySensor(coordinator, entry))
    for device_uuid, device_coordinator in device_coordinators.items():
        entities.append(JoanOnlineBinarySensor(device_coordinator, device_uuid))
        entities.append(JoanHealthBinarySensor(device_coordinator, device_uuid))
        entities.append(JoanChargingBinarySensor(device_coordinator, device_uuid))
        entities.append(JoanDashboardOkBinarySensor(device_coordinator, device_uuid))
    
    async_add_entities(entities)


class VssSleepManagerBinarySensor(CoordinatorEntity, BinarySensorEntity):
    """Problem=on when VSS global Sleep Manager Feature is enabled."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_translation_key = "vss_sleep_manager"
    _attr_icon = "mdi:sleep"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_vss_sleep_manager"

    @property
    def device_info(self) -> DeviceInfo:
        host = self._entry.data.get(CONF_HOST) or ""
        if host and not str(host).startswith(("http://", "https://")):
            host = f"http://{host}"
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}_vss")},
            name="Visionect Server (VSS)",
            manufacturer="Visionect",
            model="Software Suite",
            configuration_url=host or None,
        )

    @property
    def is_on(self) -> bool | None:
        """True = unexpected Sleep Manager on (problem for Always Online homes)."""
        entry_data = self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id) or {}
        val = entry_data.get("vss_sleep_manager_enabled")
        if val is None:
            return None
        # Cyclic Sleep Schedule needs Sleep Manager — not a problem then.
        if entry_data.get("vss_sleep_manager_cyclic_in_use"):
            return False
        # User opted out of the Sleep Manager warning (intentional VSS sleep).
        if not entry_data.get("warn_sleep_manager", True):
            return False
        return bool(val)

    @property
    def extra_state_attributes(self):
        entry_data = self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id) or {}
        raw = entry_data.get("vss_sleep_manager_enabled")
        return {
            "sleep_manager_raw": None if raw is None else bool(raw),
            "cyclic_sleep_in_use": bool(
                entry_data.get("vss_sleep_manager_cyclic_in_use")
            ),
            "auto_disable": bool(
                entry_data.get("auto_disable_sleep_manager", True)
            ),
            "warn_enabled": bool(entry_data.get("warn_sleep_manager", True)),
            "hint": (
                "When Sleep Manager is on without Cyclic Sleep Schedule, tablets "
                "sleep until ScheduledWakeup and cannot be woken remotely. "
                "Use Repair / Disable Sleep Manager button, or VSS "
                "Settings → Global → Features → Sleep Manager. "
                "To keep Sleep Manager without alerts, turn off the warning in "
                "integration options → Sleep Manager (VSS)."
            ),
        }

class JoanOnlineBinarySensor(VisionectEntity, BinarySensorEntity):
    """Binary sensor showing online/offline state of the device."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_has_entity_name = True

    def __init__(self, coordinator, device_uuid):
        super().__init__(coordinator, device_uuid)
        self._attr_unique_id = f"{device_uuid}_online"
        self._attr_translation_key = "online"

    @property
    def is_on(self) -> bool:
        """Return True if device is connected (online, sleeping, or charging)."""
        data = self.coordinator.data.get(self.uuid, {})
        status = data.get("Status", {})
        val = data.get("State", status.get("State"))
        return is_vss_device_connected(val)



class JoanHealthBinarySensor(VisionectEntity, BinarySensorEntity):
    """Binary sensor indicating if device has any diagnostic problems (orphaned session)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator, device_uuid):
        super().__init__(coordinator, device_uuid)
        self._attr_unique_id = f"{device_uuid}_health"
        self._attr_translation_key = "health_status"
        # Fallback name if translation missing
        self._attr_name = "Health Status"

    @property
    def is_on(self) -> bool:
        """Return True if device has problems."""
        data = self.coordinator.data.get(self.uuid)
        if data and data.get("OrphanError"):
            return True
        return False

    @property
    def extra_state_attributes(self):
        """Return the state attributes."""
        data = self.coordinator.data.get(self.uuid)
        if data and data.get("OrphanError"):
            return {
                "error_message": data["OrphanError"]
            }
        return {}

class JoanChargingBinarySensor(VisionectEntity, BinarySensorEntity):
    """Binary sensor indicating if device is charging."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_has_entity_name = True

    def __init__(self, coordinator, device_uuid):
        super().__init__(coordinator, device_uuid)
        self._attr_unique_id = f"{device_uuid}_is_charging"
        self._attr_translation_key = "is_charging"

    @property
    def is_on(self) -> bool:
        """Return True if device is charging."""
        data = self.coordinator.data.get(self.uuid)
        if data and "Status" in data:
             status = data.get("Status", {}) or {}
             is_charging_raw = str(status.get("IsCharging", "")).strip().lower()
             charger_raw = str(status.get("Charger", "")).strip().lower()
             return (
                 is_charging_raw in {"1", "true", "yes", "on", "charging"}
                 or charger_raw in {"1", "true", "yes", "on", "charging", "ac", "usb", "plugged", "plugged_in"}
             )
        return False


class JoanDashboardOkBinarySensor(VisionectEntity, BinarySensorEntity):
    """True when the VSS session URL matches the expected AppDaemon dashboard."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator, device_uuid):
        super().__init__(coordinator, device_uuid)
        self._attr_unique_id = f"{device_uuid}_dashboard_ok"
        self._attr_translation_key = "dashboard_ok"

    @property
    def is_on(self) -> bool | None:
        entry_id = getattr(self.coordinator, "config_entry", None)
        if entry_id is None:
            return None
        entry_data = self.hass.data.get(DOMAIN, {}).get(entry_id.entry_id) or {}
        expected = resolve_expected_dashboard_url(entry_data, self.uuid)
        if not expected:
            return None
        current = get_configured_url_from_coordinator(self.coordinator, self.uuid)
        if not current:
            return False
        api = entry_data.get("api")
        if api is None:
            return None
        return urls_equivalent(api, current, expected)

    @property
    def extra_state_attributes(self):
        entry_id = getattr(self.coordinator, "config_entry", None)
        if entry_id is None:
            return None
        entry_data = self.hass.data.get(DOMAIN, {}).get(entry_id.entry_id) or {}
        expected = resolve_expected_dashboard_url(entry_data, self.uuid)
        current = get_configured_url_from_coordinator(self.coordinator, self.uuid)
        if not expected:
            return None
        return {
            "expected_url": expected,
            "configured_url": current or "",
        }