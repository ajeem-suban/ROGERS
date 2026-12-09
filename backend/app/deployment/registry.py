# backend/app/deployment/registry.py
"""Provider registry for deployment back‑ends.
Maps a platform name (e.g. "docker", "vercel") to a concrete
DeploymentProvider implementation.
"""

from .providers.docker_provider import DockerProvider
from .providers.vercel_provider import VercelProvider

_provider_map = {
    "docker": DockerProvider(),
    "vercel": VercelProvider(),
}

def get_provider(name: str):
    """Return the provider instance for *name* or ``None`` if unknown."""
    return _provider_map.get(name.lower())
