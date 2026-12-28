from __future__ import annotations

import httpx2

from remote.base import BaseAdapter
from remote.config import PlatformConfig
from remote.crypto import CredentialCipher
from remote.exceptions import ConfigurationError
from remote.models import Platform
from remote.store import CredentialProvider, SessionStore


class AdapterRegistry:
    """Registry and factory for remote OJ platform adapters."""

    def __init__(self) -> None:
        self._adapters: dict[Platform, type[BaseAdapter]] = {}

    def register(self, adapter_cls: type[BaseAdapter]) -> type[BaseAdapter]:
        self._adapters[adapter_cls.platform] = adapter_cls
        return adapter_cls

    def get_class(self, platform: Platform) -> type[BaseAdapter]:
        adapter_cls = self._adapters.get(platform)
        if adapter_cls is None:
            raise ConfigurationError(
                f"No adapter registered for platform {platform.value!r}",
                platform=platform,
            )
        return adapter_cls

    def platforms(self) -> list[Platform]:
        return list(self._adapters.keys())

    def create(
        self,
        platform: Platform,
        *,
        store: SessionStore,
        config: PlatformConfig | None = None,
        cipher: CredentialCipher | None = None,
        credential_provider: CredentialProvider | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> BaseAdapter:
        adapter_cls = self.get_class(platform)
        return adapter_cls(
            store=store,
            config=config,
            cipher=cipher,
            credential_provider=credential_provider,
            transport=transport,
        )


default_registry = AdapterRegistry()
