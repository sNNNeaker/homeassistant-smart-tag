"""Adds config flow for SMART tag."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, UnitOfLength
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.util.unit_conversion import DistanceConverter
from homeassistant.util.unit_system import METRIC_SYSTEM

from .api import (
    SmartTagApiAuthError,
    SmartTagApiClient,
    SmartTagApiError,
    SmartTagApiNetworkError,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_AFTERNOON_END,
    CONF_AFTERNOON_START,
    CONF_APPROACH_DISTANCE,
    CONF_DELAYED_START_DAYS,
    CONF_MORNING_END,
    CONF_MORNING_START,
    CONF_REFRESH_TOKEN,
    CONF_WEEKDAYS_ONLY,
    DEFAULT_AFTERNOON_END,
    DEFAULT_AFTERNOON_START,
    DEFAULT_APPROACH_DISTANCE,
    DEFAULT_DELAYED_START_DAYS,
    DEFAULT_MORNING_END,
    DEFAULT_MORNING_START,
    DEFAULT_WEEKDAYS_ONLY,
    DOMAIN,
    LOGGER,
    WEEKDAYS,
)
from .photo_source import CONF_PHOTO_SOURCE, CONF_PHOTO_SOURCES

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant


class SmartTagConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for SMART tag."""

    VERSION = 1

    async def _async_login(
        self, email: str, password: str, errors: dict[str, str]
    ) -> SmartTagApiClient | None:
        """Log in and check for students; set errors and return None on failure."""
        client = SmartTagApiClient(async_create_clientsession(self.hass))
        try:
            await client.login(email, password)
            students = await client.get_students()
        except SmartTagApiAuthError as exception:
            LOGGER.warning(exception)
            errors["base"] = "auth"
        except SmartTagApiNetworkError as exception:
            LOGGER.error(exception)
            errors["base"] = "connection"
        except SmartTagApiError as exception:
            LOGGER.exception(exception)
            errors["base"] = "unknown"
        else:
            if students:
                return client
            errors["base"] = "no_students"
        return None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            client = await self._async_login(email, user_input[CONF_PASSWORD], errors)
            if client is not None:
                await self.async_set_unique_id(email.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=email,
                    data={
                        CONF_EMAIL: email,
                        CONF_ACCESS_TOKEN: client.access_token,
                        CONF_REFRESH_TOKEN: client.refresh_token,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EMAIL,
                        # prefill with the email they entered
                        default=user_input.get(CONF_EMAIL, vol.UNDEFINED)
                        if user_input
                        else vol.UNDEFINED,
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.EMAIL,
                        ),
                    ),
                    vol.Required(CONF_PASSWORD): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD,
                        ),
                    ),
                },
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Handle a reauthentication request."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            client = await self._async_login(
                entry.data[CONF_EMAIL], user_input[CONF_PASSWORD], errors
            )
            if client is not None:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_ACCESS_TOKEN: client.access_token,
                        CONF_REFRESH_TOKEN: client.refresh_token,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD,
                        ),
                    ),
                },
            ),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,  # noqa: ARG004
    ) -> SmartTagOptionsFlow:
        """Return the options flow."""
        return SmartTagOptionsFlow()


def _photo_students(
    hass: HomeAssistant, entry: ConfigEntry
) -> list[tuple[str, str, str | None]]:
    """Return (student id, name, own photo entity id) sorted by name."""
    registry = er.async_get(hass)
    students = [
        (
            str(student_id),
            data.student.full_name,
            registry.async_get_entity_id(
                "image", DOMAIN, f"{entry.entry_id}_{student_id}_photo"
            ),
        )
        for student_id, data in entry.runtime_data.coordinator.data.items()
    ]
    return sorted(students, key=lambda student: student[1])


class SmartTagOptionsFlow(OptionsFlow):
    """Options flow: ride windows used for adaptive polling and photo sources."""

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._photo_sources: dict[str, str] | None = None
        self._photo_index = 0

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Show the options menu."""
        return self.async_show_menu(
            step_id="init", menu_options=["ride_windows", "photos"]
        )

    async def async_step_photos(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the photo source of one student per form."""
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        students = _photo_students(self.hass, self.config_entry)
        if not students:
            return self.async_abort(reason="no_students")
        if self._photo_sources is None:
            self._photo_sources = dict(
                self.config_entry.options.get(CONF_PHOTO_SOURCES, {})
            )
        if user_input is not None:
            student_id = students[self._photo_index][0]
            if source := user_input.get(CONF_PHOTO_SOURCE):
                self._photo_sources[student_id] = source
            else:
                self._photo_sources.pop(student_id, None)
            self._photo_index += 1
        if self._photo_index >= len(students):
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_PHOTO_SOURCES: self._photo_sources,
                }
            )
        student_id, name, own_entity_id = students[self._photo_index]
        return self.async_show_form(
            step_id="photos",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_PHOTO_SOURCE,
                        description={
                            "suggested_value": self._photo_sources.get(student_id)
                        },
                    ): selector.EntitySelector(
                        selector.EntitySelectorConfig(
                            domain="image",
                            exclude_entities=[own_entity_id] if own_entity_id else [],
                        )
                    ),
                }
            ),
            description_placeholders={"student": name},
            last_step=self._photo_index == len(students) - 1,
        )

    async def async_step_ride_windows(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the ride windows."""
        unit = (
            UnitOfLength.KILOMETERS
            if self.hass.config.units is METRIC_SYSTEM
            else UnitOfLength.MILES
        )

        if user_input is not None:
            data = dict(user_input)
            data[CONF_APPROACH_DISTANCE] = round(
                DistanceConverter.convert(
                    data[CONF_APPROACH_DISTANCE], unit, UnitOfLength.METERS
                )
            )
            return self.async_create_entry(data={**self.config_entry.options, **data})

        options = self.config_entry.options
        approach_default = round(
            DistanceConverter.convert(
                options.get(CONF_APPROACH_DISTANCE, DEFAULT_APPROACH_DISTANCE),
                UnitOfLength.METERS,
                unit,
            ),
            1,
        )
        time_selector = selector.TimeSelector()
        return self.async_show_form(
            step_id="ride_windows",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_MORNING_START,
                        default=options.get(CONF_MORNING_START, DEFAULT_MORNING_START),
                    ): time_selector,
                    vol.Required(
                        CONF_MORNING_END,
                        default=options.get(CONF_MORNING_END, DEFAULT_MORNING_END),
                    ): time_selector,
                    vol.Required(
                        CONF_AFTERNOON_START,
                        default=options.get(
                            CONF_AFTERNOON_START, DEFAULT_AFTERNOON_START
                        ),
                    ): time_selector,
                    vol.Required(
                        CONF_AFTERNOON_END,
                        default=options.get(CONF_AFTERNOON_END, DEFAULT_AFTERNOON_END),
                    ): time_selector,
                    vol.Required(
                        CONF_WEEKDAYS_ONLY,
                        default=options.get(CONF_WEEKDAYS_ONLY, DEFAULT_WEEKDAYS_ONLY),
                    ): selector.BooleanSelector(),
                    vol.Required(
                        CONF_DELAYED_START_DAYS,
                        default=options.get(
                            CONF_DELAYED_START_DAYS, DEFAULT_DELAYED_START_DAYS
                        ),
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=WEEKDAYS,
                            multiple=True,
                            mode=selector.SelectSelectorMode.LIST,
                            translation_key="weekday",
                        )
                    ),
                    vol.Required(
                        CONF_APPROACH_DISTANCE, default=approach_default
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            mode=selector.NumberSelectorMode.BOX,
                            min=0.1,
                            max=20,
                            step=0.1,
                            unit_of_measurement=unit,
                        )
                    ),
                }
            ),
        )
