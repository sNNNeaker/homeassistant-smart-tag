"""Image platform for smart_tag: the student's photo."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.image import ImageEntity, ImageEntityDescription
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .api import SmartTagApiError
from .const import LOGGER
from .entity import SmartTagEntity
from .photo_source import (
    ATTR_PHOTO_SOURCE,
    CONF_PHOTO_SOURCES,
    async_fetch_source_image,
    source_last_updated,
)

if TYPE_CHECKING:
    from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .coordinator import SmartTagCoordinator
    from .data import SmartTagEntry

ENTITY_DESCRIPTION = ImageEntityDescription(
    key="photo",
    translation_key="photo",
    icon="mdi:account-box",
)

# School photos change about once a year; check daily.
PHOTO_REFRESH = timedelta(hours=24)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: SmartTagEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the image platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        SmartTagStudentPhoto(coordinator, student_id) for student_id in coordinator.data
    )


class SmartTagStudentPhoto(SmartTagEntity, ImageEntity):
    """The student's photo from the parent portal."""

    def __init__(self, coordinator: SmartTagCoordinator, student_id: int) -> None:
        """Initialize the image."""
        SmartTagEntity.__init__(self, coordinator, student_id, ENTITY_DESCRIPTION.key)
        ImageEntity.__init__(self, coordinator.hass)
        self.entity_description = ENTITY_DESCRIPTION
        self._image: bytes | None = None
        self._checked: datetime | None = None
        self._fetching = False
        self._photo_source: str | None = coordinator.config_entry.options.get(
            CONF_PHOTO_SOURCES, {}
        ).get(str(student_id))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the picked photo source, if any."""
        if self._photo_source:
            return {ATTR_PHOTO_SOURCE: self._photo_source}
        return None

    async def async_added_to_hass(self) -> None:
        """Fetch the photo once the entity is added."""
        await super().async_added_to_hass()
        if self._photo_source:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [self._photo_source], self._async_source_changed
                )
            )
            self._sync_from_source(self.hass.states.get(self._photo_source))
            return
        await self._async_refresh_photo()

    def _sync_from_source(self, state: State | None) -> bool:
        """Take the picked entity's timestamp; return True if it changed."""
        value = source_last_updated(state.state if state else None)
        new = dt_util.parse_datetime(value) if value else None
        if new == self._attr_image_last_updated:
            return False
        self._attr_image_last_updated = new
        return True

    @callback
    def _async_source_changed(self, event: Event[EventStateChangedData]) -> None:
        """Follow the picked entity when its picture changes."""
        if self._sync_from_source(event.data["new_state"]):
            self.async_write_ha_state()

    def _refresh_due(self) -> bool:
        """Return whether the portal photo should be fetched again."""
        if self._checked is None:
            return True
        return dt_util.utcnow() - self._checked >= PHOTO_REFRESH

    @callback
    def _handle_coordinator_update(self) -> None:
        """Re-check the photo once a day (or after a failed fetch)."""
        if not self._photo_source and not self._fetching and self._refresh_due():
            self.hass.async_create_task(self._async_refresh_photo())
        super()._handle_coordinator_update()

    async def _async_refresh_photo(self) -> None:
        """Fetch the photo; keep the old one if the API is unreachable."""
        data = self.student_data
        location = data.student.photo_location if data else None
        self._fetching = True
        try:
            photo = (
                await self.coordinator.client.get_photo(location) if location else None
            )
        except SmartTagApiError as exception:
            LOGGER.debug("Could not fetch photo: %s", exception)
            return
        finally:
            self._fetching = False
        self._checked = dt_util.utcnow()
        image, content_type = photo if photo else (None, "image/jpeg")
        if image != self._image:
            self._image = image
            self._attr_content_type = content_type
            self._attr_image_last_updated = self._checked if image else None
            self.async_write_ha_state()

    async def async_image(self) -> bytes | None:
        """Return the photo bytes."""
        if self._photo_source:
            result = await async_fetch_source_image(
                self.hass, self._photo_source, self.entity_id
            )
            if result is None:
                return None
            self._attr_content_type = result[1]
            return result[0]
        return self._image
