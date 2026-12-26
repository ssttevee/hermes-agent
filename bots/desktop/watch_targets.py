"""Additional, view-only RFB sources. Never resolve via the default desktop."""
from __future__ import annotations

import asyncio
import contextvars
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bots.desktop import screen_registry
from hermes_constants import hermes_home_key

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Target:
    label: str
    version: tuple
    opener: Any


def inventory() -> dict[str, Target]:
    key = hermes_home_key()
    generation = screen_registry.registry_generation(scope=key)
    result = {}
    for provider in screen_registry.list_providers(scope=key):
        try:
            offer = getattr(provider, 'watch_targets', None)
            if not offer or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,96}', provider.name):
                continue
            for local, (label, revision, opener) in offer(key).items():
                if (re.fullmatch(r'[a-zA-Z0-9_.-]{1,96}', local) and isinstance(label, str)
                        and 0 < len(label.strip()) <= 96 and isinstance(revision, str)
                        and revision and callable(opener)):
                    result[f'{provider.name}/{local}'] = Target(label, (key, generation, revision), opener)
        except Exception:
            logger.warning('Skipping invalid watch target inventory')
    if generation != screen_registry.registry_generation(scope=key):
        return {}
    return result


def _resolve(binding):
    from agent.runtime_scope import bind_profile_scope
    target_id, version = binding
    with bind_profile_scope(Path(version[0]), hydrate_secrets=False):
        item = inventory().get(target_id)
        if not item or item.version != version:
            raise OSError('Watch target no longer available')
        return item.opener, contextvars.copy_context()


async def check(binding):
    await asyncio.to_thread(_resolve, binding)


async def open_watch(binding):
    opener, context = await asyncio.to_thread(_resolve, binding)
    async def dial():
        return await opener()
    reader, writer = await asyncio.wait_for(asyncio.create_task(dial(), context=context), 15)
    try:
        await check(binding)
        return reader, writer, None
    except BaseException:
        writer.close()
        raise
