"""
Path interpretation rules (B-mode last trigger).
"""

from pathlib import Path

ASSET_ROOT_TRIGGERS = {
    "textures", "texture",
    "images", "image",
    "assets", "asset",
    "resources", "resource",
    "media", "footage",
    "source", "sources",
    "src"
}

def compute_preserved_subpath(src: Path) -> Path:
    """
    B-mode:
    - Find last trigger folder
    - Preserve everything *after* it
    - If none, use the immediate parent folder
    """
    parts = list(src.parts)
    lower = [p.lower() for p in parts[:-1]]

    last = None
    for i, p in enumerate(lower):
        if p in ASSET_ROOT_TRIGGERS:
            last = i

    if last is not None:
        preserved = parts[last + 1 : -1]
        return Path(*preserved) / src.name

    # Fallback: use immediate parent
    parent = src.parent.name
    return Path(parent) / src.name
