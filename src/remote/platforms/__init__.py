"""Platform-specific remote OJ adapters."""

from remote.platforms.codeforces import CodeforcesAdapter
from remote.platforms.hdu import HDUAdapter
from remote.platforms.lightoj import LightOJAdapter
from remote.platforms.openjudge import OpenJudgeAdapter
from remote.platforms.sdut import SDUTAdapter
from remote.registry import default_registry

default_registry.register(CodeforcesAdapter)
default_registry.register(HDUAdapter)
default_registry.register(LightOJAdapter)
default_registry.register(OpenJudgeAdapter)
default_registry.register(SDUTAdapter)

__all__ = [
    "CodeforcesAdapter",
    "HDUAdapter",
    "LightOJAdapter",
    "OpenJudgeAdapter",
    "SDUTAdapter",
]
