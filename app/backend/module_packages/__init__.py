"""Module packages: one folder per module (see docs/MODULE_AUTHORING.md).

Private layer: when the LAYER_PATH env var points at a folder with a
`modules/` subfolder (the instance owner's own private layer, mounted
read-only into the container at /layer), that folder is appended to this
package's __path__. Layer modules then import as `module_packages.<id>...`
exactly like core modules, so every place that builds a module import name
keeps working unchanged. Core folders stay first on the path, and
module_registry.discover_manifests() refuses a layer module whose id matches
a core one (the core copy would otherwise silently win the import).

Read straight from os.environ (not config.settings) so importing this package
never pulls in the settings module.
"""

import os
from pathlib import Path


def _layer_modules_dir() -> Path | None:
    raw = os.environ.get("LAYER_PATH", "").strip()
    if not raw:
        return None
    path = Path(raw) / "modules"
    return path if path.is_dir() else None


_LAYER_MODULES = _layer_modules_dir()
if _LAYER_MODULES is not None and str(_LAYER_MODULES) not in __path__:
    __path__.append(str(_LAYER_MODULES))
