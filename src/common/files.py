"""Write pipeline metadata files atomically."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_manifest(path: Path, manifest: dict) -> None:
    """Replace the manifest atomically so readers see a complete JSON document."""
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary_path = Path(file.name)
        try:
            json.dump(manifest, file, indent=2)
            file.write("\n")
            file.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
