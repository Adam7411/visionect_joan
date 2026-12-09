import logging
import secrets
from typing import Any, Dict, List, Tuple

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.const import CONF_HOST, CONF_USERNAME, CONF_PASSWORD
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import selector

from .api import VisionectAPI
from .const import (
    DOMAIN,
    CONF_API_KEY,
    CONF_API_SECRET,
    CONF_VIEWS,
    CONF_VIEW_NAME,
    CONF_VIEW_URL,
    CONF_CLEANUP_MAX_AGE,
    CONF_CLEANUP_INTERVAL,
    CONF_TABLET_LANGUAGE,
    CONF_OLLAMA_ENABLED,
    CONF_OLLAMA_URL,
    CONF_OLLAMA_API_KEY,
    CONF_OLLAMA_MODEL,
    CONF_OLLAMA_INTERVAL_MIN,
    CONF_BATTERY_LOW_THRESHOLD_PCT,
    CONF_BATTERY_TABLET_ALERT_ENABLED,
    CONF_BATTERY_HA_LOW_NOTIFICATION_ENABLED,
    CONF_BATTERY_HA_FULL_NOTIFICATION_ENABLED,
    CONF_BATTERY_GUARD_INTERVAL_SEC,
    CONF_ERROR_CODE_HA_NOTIFICATION_ENABLED,
    CONF_OFFLINE_HA_NOTIFICATION_ENABLED,
    CONF_OFFLINE_THRESHOLD_HOURS,
    CONF_HEALTH_HA_NOTIFICATION_ENABLED,
    CONF_AUTO_DISABLE_SLEEP_MANAGER,
    CONF_WARN_SLEEP_MANAGER,
    OFFLINE_THRESHOLD_HOUR_CHOICES,
    CONF_RECOVERY_PAGE_TOKEN,
    CONF_APPLY_DEFAULT_URL_TO_VSS,
)
from .recovery_http import build_recovery_page_url, build_vss_settings_url

_LOGGER = logging.getLogger(__name__)

_CREDENTIAL_KEYS = (
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_API_KEY,
    CONF_API_SECRET,
)


def _host_display_ip(host: str) -> str:
    return host.replace("http://", "").replace("https://", "").split(":")[0]


def _entry_title_from_host(host: str, device_count: int = 0) -> str:
    title = f"Visionect Joan ({_host_display_ip(host)})"
    if device_count > 0:
        title += f" - {device_count} devices"
    return title


def _merge_credentials(
    base_data: Dict[str, Any],
    user_input: Dict[str, Any],
    *,
    keep_secrets_when_blank: bool = False,
) -> Dict[str, Any]:
    """Build config entry data; blank password/secret keeps previous value when requested."""
    merged = {**base_data, CONF_HOST: user_input[CONF_HOST]}
    for key in _CREDENTIAL_KEYS:
        value = user_input.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if not text and keep_secrets_when_blank and key in (CONF_PASSWORD, CONF_API_SECRET):
            continue
        if text or not keep_secrets_when_blank:
            merged[key] = text if text else value
    return merged


class VisionectJoanConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for Visionect Joan server."""
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return VisionectJoanOptionsFlowHandler(config_entry)

    async def _async_validate_server(
        self, connection_data: Dict[str, Any]
    ) -> tuple[Dict[str, str], int | None]:
        """Test VSS connectivity; return (errors, device_count)."""
        errors: Dict[str, str] = {}
        try:
            api = VisionectAPI(
                self.hass,
                connection_data[CONF_HOST],
                connection_data.get(CONF_USERNAME),
                connection_data.get(CONF_PASSWORD),
                connection_data.get(CONF_API_KEY),
                connection_data.get(CONF_API_SECRET),
            )
            if not await api.async_test_authentication():
                return {"base": "auth_failed"}, None
            devices = await api.async_get_all_devices()
            return {}, len(devices or [])
        except Exception as ex:
            _LOGGER.error("Error during VSS connection test: %s", str(ex))
            return {"base": "cannot_connect"}, None

    def _connection_schema(
        self,
        *,
        defaults: Dict[str, Any] | None = None,
        prefill_secrets: bool = True,
    ) -> vol.Schema:
        defaults = defaults or {}
        return vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=defaults.get(CONF_HOST, ""),
                ): str,
                vol.Optional(
                    CONF_USERNAME,
                    default=defaults.get(CONF_USERNAME, ""),
                ): str,
                vol.Optional(
                    CONF_PASSWORD,
                    default=defaults.get(CONF_PASSWORD, "") if prefill_secrets else "",
                ): str,
                vol.Optional(
                    CONF_API_KEY,
                    default=defaults.get(CONF_API_KEY, ""),
                ): str,
                vol.Optional(
                    CONF_API_SECRET,
                    default=defaults.get(CONF_API_SECRET, "") if prefill_secrets else "",
                ): str,
            }
        )

    async def async_step_user(self, user_input=None):
        """Initial step: server credentials."""
        errors: Dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HOST])
            self._abort_if_unique_id_configured()

            errors, device_count = await self._async_validate_server(user_input)
            if not errors and device_count is not None:
                return self.async_create_entry(
                    title=_entry_title_from_host(user_input[CONF_HOST], device_count),
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self._connection_schema(),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input=None):
        """Change VSS backend URL/port (e.g. after moving the add-on off :8081)."""
        errors: Dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        current = reconfigure_entry.data

        if user_input is not None:
            new_data = _merge_credentials(
                current, user_input, keep_secrets_when_blank=True
            )
            await self.async_set_unique_id(new_data[CONF_HOST])
            self._abort_if_unique_id_configured(updates=reconfigure_entry)

            errors, device_count = await self._async_validate_server(new_data)
            if not errors and device_count is not None:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    unique_id=new_data[CONF_HOST],
                    data=new_data,
                    title=_entry_title_from_host(new_data[CONF_HOST], device_count),
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._connection_schema(
                defaults=current,
                prefill_secrets=False,
            ),
            errors=errors,
        )


class VisionectJoanOptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow: add/remove/edit predefined views used by selectors."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        # Do NOT assign to self.config_entry (deprecated in HA >= 2025.12)
        self._entry = config_entry
        self._views: List[Dict[str, str]] = self._ensure_views_list(
            config_entry.options.get(CONF_VIEWS, [])
        )
        self._edit_index: int | None = None

    def _ensure_views_list(self, raw) -> List[Dict[str, str]]:
        """Return a list of dicts [{'name','url'}], regardless of legacy format."""
        views: List[Dict[str, str]] = []
        if isinstance(raw, list):
            for item in raw:
                # accept dict-like entries only
                name = str(item.get("name", "")).strip()
                url = str(item.get("url", "")).strip()
                if name and url:
                    views.append({"name": name, "url": url})
        elif isinstance(raw, str):
            # legacy "Name: URL" per line format
            for line in raw.strip().splitlines():
                line = line.strip()
                if not line or ":" not in line:
                    continue
                name, url = line.split(":", 1)
                name, url = name.strip(), url.strip()
                if name and url:
                    views.append({"name": name, "url": url})
        return views

    def _labels_map(self) -> Tuple[List[str], Dict[str, int]]:
        """Build display labels list and map back to indices, ensuring uniqueness."""
        labels: List[str] = []
        label_to_index: Dict[str, int] = {}

        counts: Dict[str, int] = {}
        bases: List[str] = []
        for idx, v in enumerate(self._views):
            base = (v.get("name") or "").strip() or f"View {idx+1}"
            bases.append(base)
            counts[base] = counts.get(base, 0) + 1

        for idx, base in enumerate(bases):
            label = base if counts[base] == 1 else f"{base} ({idx+1})"
            # ensure label uniqueness
            while label in label_to_index:
                label = f"{label}*"
            labels.append(label)
            label_to_index[label] = idx

        return labels, label_to_index

    def _save(self) -> config_entries.FlowResult:
        data = {**self._entry.options}
        data[CONF_VIEWS] = self._views
        return self.async_create_entry(title="", data=data)

    async def async_step_init(self, user_input=None):
        return await self.async_step_menu()

    async def async_step_menu(self, user_input=None):
        """Main Menu: Choose between Views management or General Settings."""
        return self.async_show_menu(
            step_id="menu",
            menu_options=(
                "views_menu",
                "recovery_page",
                "cache_cleanup",
                "tablet_language",
                "notifications",
                "sleep_manager",
                "ollama",
            ),
        )

    async def async_step_notifications(self, user_input=None):
        """Notifications: battery and VSS error codes."""
        return self.async_show_menu(
            step_id="notifications",
            menu_options=(
                "battery_alerts",
                "error_code_alerts",
                "offline_alerts",
                "health_alerts",
            ),
        )

    async def async_step_recovery_page(self, user_input=None):
        """Default URL for VSS HTML Backend — token + optional PUT via /api/config."""
        errors: Dict[str, str] = {}
        if user_input is not None:
            token = str(user_input.get(CONF_RECOVERY_PAGE_TOKEN, "")).strip()
            if not token:
                token = secrets.token_urlsafe(18)
            apply_vss = bool(user_input.get(CONF_APPLY_DEFAULT_URL_TO_VSS, False))
            new_options = {
                **self._entry.options,
                CONF_RECOVERY_PAGE_TOKEN: token,
                CONF_APPLY_DEFAULT_URL_TO_VSS: apply_vss,
            }
            if apply_vss:
                recovery_url = build_recovery_page_url(
                    self.hass, self._entry.entry_id, token
                )
                entry_data = (self.hass.data.get(DOMAIN) or {}).get(
                    self._entry.entry_id
                ) or {}
                api = entry_data.get("api")
                if api is None:
                    errors["base"] = "vss_api_unavailable"
                else:
                    ok = await api.async_set_default_url(recovery_url)
                    if not ok:
                        errors["base"] = "vss_default_url_failed"
            if not errors:
                return self.async_create_entry(title="", data=new_options)

        cur = str(self._entry.options.get(CONF_RECOVERY_PAGE_TOKEN, "")).strip()
        recovery_url = (
            build_recovery_page_url(self.hass, self._entry.entry_id, cur)
            if cur
            else ""
        )
        vss_settings_url = build_vss_settings_url(
            str(self._entry.data.get(CONF_HOST, "") or "")
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_RECOVERY_PAGE_TOKEN,
                    default=cur,
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(
                    CONF_APPLY_DEFAULT_URL_TO_VSS,
                    default=bool(
                        self._entry.options.get(CONF_APPLY_DEFAULT_URL_TO_VSS, False)
                    ),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="recovery_page",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "recovery_url": recovery_url
                or "— submit once with an empty token field, then open this step again —",
                "vss_settings_url": vss_settings_url,
            },
        )

    async def async_step_views_menu(self, user_input=None):
        """Sub-menu: Add / Remove / Edit views."""
        return self.async_show_menu(
            step_id="views_menu",
            menu_options=("add_view", "delete_view", "edit_view"),
        )

    async def async_step_add_view(self, user_input=None):
        """Add a single view (Name + URL)."""
        errors: Dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_VIEW_NAME, "")).strip()
            url = str(user_input.get(CONF_VIEW_URL, "")).strip()
            if not name or not url:
                errors["base"] = "invalid_data"
            elif any(v["name"] == name for v in self._views):
                errors["base"] = "name_exists"
            else:
                self._views.append({"name": name, "url": url})
                return self._save()

        schema = vol.Schema(
            {
                vol.Required(CONF_VIEW_NAME): str,
                vol.Required(CONF_VIEW_URL): str,
            }
        )
        return self.async_show_form(step_id="add_view", data_schema=schema, errors=errors)

    async def async_step_delete_view(self, user_input=None):
        """Remove a view from the list (select by name/label)."""
        if not self._views:
            return await self.async_step_views_menu()

        labels, label_to_index = self._labels_map()

        if user_input is not None:
            selected_label = user_input.get("view_to_delete")
            if isinstance(selected_label, str) and selected_label in label_to_index:
                index = label_to_index[selected_label]
                if 0 <= index < len(self._views):
                    self._views.pop(index)
                    return self._save()
            # invalid selection -> back to menu
            return await self.async_step_views_menu()

        schema = vol.Schema({vol.Required("view_to_delete"): vol.In(labels)})
        return self.async_show_form(step_id="delete_view", data_schema=schema)

    async def async_step_edit_view(self, user_input=None):
        """Step 1: Select which view to edit."""
        if not self._views:
            return await self.async_step_views_menu()

        labels, label_to_index = self._labels_map()

        if user_input is not None:
            selected_label = user_input.get("view_to_edit")
            if isinstance(selected_label, str) and selected_label in label_to_index:
                self._edit_index = label_to_index[selected_label]
                return await self.async_step_edit_view_form()
            # invalid selection -> back to menu
            return await self.async_step_views_menu()

        schema = vol.Schema({vol.Required("view_to_edit"): vol.In(labels)})
        return self.async_show_form(step_id="edit_view", data_schema=schema)

    async def async_step_edit_view_form(self, user_input=None):
        """Step 2: Edit selected view (Name + URL) with defaults prefilled."""
        if self._edit_index is None or not (0 <= self._edit_index < len(self._views)):
            # safety: go back if index lost
            return await self.async_step_views_menu()

        current = self._views[self._edit_index]
        errors: Dict[str, str] = {}

        if user_input is not None:
            new_name = str(user_input.get("new_view_name", "")).strip()
            new_url = str(user_input.get("new_view_url", "")).strip()
            if not new_name or not new_url:
                errors["base"] = "invalid_data"
            elif any(v["name"] == new_name and i != self._edit_index for i, v in enumerate(self._views)):
                errors["base"] = "name_exists"
            else:
                self._views[self._edit_index] = {"name": new_name, "url": new_url}
                self._edit_index = None
                return self._save()

        schema = vol.Schema(
            {
                vol.Required("new_view_name", default=current.get("name", "")): str,
                vol.Required("new_view_url", default=current.get("url", "")): str,
            }
        )
        return self.async_show_form(step_id="edit_view_form", data_schema=schema, errors=errors)

    async def async_step_cache_cleanup(self, user_input=None):
        """Temporary files (images, HTML) — max age and cleanup schedule."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            merged[CONF_CLEANUP_MAX_AGE] = int(merged[CONF_CLEANUP_MAX_AGE])
            merged[CONF_CLEANUP_INTERVAL] = int(merged[CONF_CLEANUP_INTERVAL])
            return self.async_create_entry(title="", data=merged)

        current_age = float(self._entry.options.get(CONF_CLEANUP_MAX_AGE, 24))
        current_interval = float(self._entry.options.get(CONF_CLEANUP_INTERVAL, 6))
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CLEANUP_MAX_AGE,
                    default=current_age,
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_CLEANUP_INTERVAL,
                    default=current_interval,
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="cache_cleanup", data_schema=schema)

    async def async_step_tablet_language(self, user_input=None):
        """Language used for generated tablet content (not related to battery or Ollama)."""
        if user_input is not None:
            new_options = {**self._entry.options, **user_input}
            return self.async_create_entry(title="", data=new_options)

        cur = str(self._entry.options.get(CONF_TABLET_LANGUAGE, "auto"))
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_TABLET_LANGUAGE,
                    default=cur,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": "auto", "label": "Auto (Home Assistant)"},
                            {"value": "en", "label": "English"},
                            {"value": "pl", "label": "Polski"},
                            {"value": "de", "label": "Deutsch"},
                            {"value": "fr", "label": "Français"},
                            {"value": "es", "label": "Español"},
                            {"value": "nl", "label": "Nederlands"},
                            {"value": "cs", "label": "Čeština"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="tablet_language", data_schema=schema)

    async def async_step_battery_alerts(self, user_input=None):
        """Low-battery threshold and tablet / Home Assistant notifications."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            merged[CONF_BATTERY_LOW_THRESHOLD_PCT] = int(merged[CONF_BATTERY_LOW_THRESHOLD_PCT])
            merged[CONF_BATTERY_GUARD_INTERVAL_SEC] = int(merged[CONF_BATTERY_GUARD_INTERVAL_SEC])
            return self.async_create_entry(title="", data=merged)

        thr = self._entry.options.get(CONF_BATTERY_LOW_THRESHOLD_PCT, 10)
        try:
            thr_i = int(thr)
        except (TypeError, ValueError):
            thr_i = 10
        if thr_i not in (5, 10, 15):
            thr_i = 10
        thr_s = str(thr_i)
        try:
            guard_i = int(self._entry.options.get(CONF_BATTERY_GUARD_INTERVAL_SEC, 60))
        except (TypeError, ValueError):
            guard_i = 60
        # Map legacy free-form values onto the three presets.
        if guard_i <= 90:
            _guard_preset = 60
        elif guard_i <= 210:
            _guard_preset = 120
        else:
            _guard_preset = 300
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_BATTERY_LOW_THRESHOLD_PCT,
                    default=thr_s,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": "5", "label": "5 %"},
                            {"value": "10", "label": "10 %"},
                            {"value": "15", "label": "15 %"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_BATTERY_TABLET_ALERT_ENABLED,
                    default=bool(self._entry.options.get(CONF_BATTERY_TABLET_ALERT_ENABLED, True)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_BATTERY_HA_LOW_NOTIFICATION_ENABLED,
                    default=bool(self._entry.options.get(CONF_BATTERY_HA_LOW_NOTIFICATION_ENABLED, True)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_BATTERY_HA_FULL_NOTIFICATION_ENABLED,
                    default=bool(self._entry.options.get(CONF_BATTERY_HA_FULL_NOTIFICATION_ENABLED, True)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_BATTERY_GUARD_INTERVAL_SEC,
                    default=str(_guard_preset),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": "60", "label": "Normal (60s guard)"},
                            {"value": "120", "label": "Eco (120s guard)"},
                            {"value": "300", "label": "Very Eco (300s guard — <2 updates/min)"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="battery_alerts", data_schema=schema)

    async def async_step_error_code_alerts(self, user_input=None):
        """Persistent HA notification when VSS reports a non-zero ErrorCode."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_ERROR_CODE_HA_NOTIFICATION_ENABLED,
                    default=bool(
                        self._entry.options.get(CONF_ERROR_CODE_HA_NOTIFICATION_ENABLED, True)
                    ),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="error_code_alerts", data_schema=schema)

    async def async_step_offline_alerts(self, user_input=None):
        """Persistent HA notification when a tablet stays offline."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            merged[CONF_OFFLINE_THRESHOLD_HOURS] = int(
                merged[CONF_OFFLINE_THRESHOLD_HOURS]
            )
            return self.async_create_entry(title="", data=merged)

        try:
            thr_i = int(self._entry.options.get(CONF_OFFLINE_THRESHOLD_HOURS, 4))
        except (TypeError, ValueError):
            thr_i = 4
        if thr_i not in OFFLINE_THRESHOLD_HOUR_CHOICES:
            thr_i = 4
        thr_s = str(thr_i)
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_OFFLINE_HA_NOTIFICATION_ENABLED,
                    default=bool(
                        self._entry.options.get(CONF_OFFLINE_HA_NOTIFICATION_ENABLED, True)
                    ),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_OFFLINE_THRESHOLD_HOURS,
                    default=thr_s,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": "1", "label": "1 h"},
                            {"value": "4", "label": "4 h"},
                            {"value": "24", "label": "24 h"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="offline_alerts", data_schema=schema)

    async def async_step_health_alerts(self, user_input=None):
        """Automatic HA notification when VSS reports orphan / session problems."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_HEALTH_HA_NOTIFICATION_ENABLED,
                    default=bool(
                        self._entry.options.get(CONF_HEALTH_HA_NOTIFICATION_ENABLED, False)
                    ),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="health_alerts", data_schema=schema)

    async def async_step_sleep_manager(self, user_input=None):
        """VSS global Sleep Manager: detect / auto-disable for Always Online homes."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_AUTO_DISABLE_SLEEP_MANAGER,
                    default=bool(
                        self._entry.options.get(CONF_AUTO_DISABLE_SLEEP_MANAGER, True)
                    ),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_WARN_SLEEP_MANAGER,
                    default=bool(
                        self._entry.options.get(CONF_WARN_SLEEP_MANAGER, True)
                    ),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="sleep_manager", data_schema=schema)

    async def async_step_ollama(self, user_input=None):
        """Optional periodic log analysis via Ollama (separate from battery alerts)."""
        if user_input is not None:
            merged = {**self._entry.options, **user_input}
            merged[CONF_OLLAMA_INTERVAL_MIN] = int(merged[CONF_OLLAMA_INTERVAL_MIN])
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_OLLAMA_ENABLED,
                    default=bool(self._entry.options.get(CONF_OLLAMA_ENABLED, False)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_OLLAMA_URL,
                    default=self._entry.options.get(CONF_OLLAMA_URL, "http://127.0.0.1:11434"),
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
                vol.Optional(
                    CONF_OLLAMA_API_KEY,
                    default=self._entry.options.get(CONF_OLLAMA_API_KEY, ""),
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(
                    CONF_OLLAMA_MODEL,
                    default=self._entry.options.get(CONF_OLLAMA_MODEL, "llama3.1:8b"),
                ): selector.TextSelector(selector.TextSelectorConfig()),
                vol.Optional(
                    CONF_OLLAMA_INTERVAL_MIN,
                    default=float(self._entry.options.get(CONF_OLLAMA_INTERVAL_MIN, 10)),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=2,
                        max=1440,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="ollama", data_schema=schema)