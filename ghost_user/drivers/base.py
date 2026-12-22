"""Platform-neutral device driver contract used by the shared engine."""
from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Protocol

if TYPE_CHECKING:
    from ..engine import Action, Config, Screen


@dataclass(frozen=True)
class DriverCapabilities:
    """Features a platform driver can support without changing the shared flow."""

    profiles: frozenset[str] = frozenset({"normal"})
    install: bool = False
    offline: bool = False
    resize: bool = False
    anr: bool = False
    crashes: bool = False
    memory: bool = False


class DeviceDriver(Protocol):
    platform: str
    capabilities: DriverCapabilities
    config: Config

    @property
    def device_id(self) -> str: ...

    def launch(self) -> None: ...

    def foreground(self) -> bool: ...

    def capture(self, *, scan_pixels: bool = True) -> Screen: ...

    def act(self, screen: Screen, action: Action) -> None: ...

    def crashes(self) -> dict[str, str]: ...

    def build_info(self) -> dict: ...

    def device_info(self) -> dict: ...

    def memory_usage(self) -> int | None: ...

    def reset_app(self) -> None: ...

    def environment(self, profile: str, publish: Callable[[dict], None]) -> AbstractContextManager[None]: ...
