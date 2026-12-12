"""The bot's extensions, grouped into areas (core, features, games).

Each module or package directly inside an area is one extension and needs
``async def setup(bot)``. A cog that has grown too large for one file becomes a
package: ``setup`` lives in its ``__init__`` and the modules inside it are
parts of that one extension, never loaded on their own.
"""

from pathlib import Path
import pkgutil


def extensions() -> list[str]:
    """Every extension to load, by its import name, in a stable order."""
    found = []
    for area in sorted(pkgutil.iter_modules([str(Path(__file__).parent)])):
        if not area.ispkg:
            continue
        folder = Path(__file__).parent / area.name
        found += [
            f"{__name__}.{area.name}.{part.name}"
            for part in sorted(pkgutil.iter_modules([str(folder)]))
        ]
    return found
