"""Choose the source directories to reproduce in a collection."""

from collections import defaultdict
import os
from pathlib import Path
import re


ASSET_ROOT_NAMES = {
    "textures", "texture", "images", "image", "assets", "asset",
    "resources", "resource", "media", "footage", "source", "sources", "src",
}
FILENAME_FLAGS = re.IGNORECASE if os.name == 'nt' else 0


def source_folders(source, project, collection, lookup_name, retain_hierarchy):
    parent_names = source.parent.parts
    inside_collection = source.is_relative_to(collection)

    if lookup_name:
        first = len(collection.parts) - 1 if inside_collection and collection != project else 0
        for index in reversed(range(first, len(parent_names))):
            if parent_names[index].casefold() == lookup_name:
                return parent_names[index + 1:]

    # A previously gathered path may no longer contain its lookup folder.
    if inside_collection and (lookup_name or (retain_hierarchy and collection != project)):
        return source.relative_to(collection).parts[:-1]

    if not retain_hierarchy:
        return ()

    if source.is_relative_to(project):
        return source.relative_to(project).parts[:-1]

    for index in reversed(range(len(parent_names))):
        if parent_names[index].casefold() in ASSET_ROOT_NAMES:
            return parent_names[index + 1:]

    # Keep nearby folders for scattered files without copying the drive or home directory hierarchy.
    parts = parent_names[1:] if source.anchor else parent_names
    return parts[-3:]


def lookup_folder_name(lookup):
    name = lookup.strip()
    if any(char in name for char in "/\\") or name in {".", ".."}:
        raise ValueError("Enter one folder name for Lookup Folder")
    return name.casefold()


def collection_folders(resources, project, collection, retain_hierarchy, trim_single_child_folders, lookup_name):
    paths = {media.path for resource in resources for media in resource.files}
    if not retain_hierarchy and not lookup_name:
        return dict.fromkeys(paths, Path())

    folders = {
        path: source_folders(path, project, collection, lookup_name, retain_hierarchy)
        for path in paths
    }
    if not trim_single_child_folders:
        return {path: Path(*parts) for path, parts in folders.items()}

    children = defaultdict(set)
    for path, parts in folders.items():
        for index, name in enumerate((*parts, path.name)):
            children[parts[:index]].add(name)

    trimmed = {}
    for path, parts in folders.items():
        # Keep branch points and the final source folder.
        keep = [name for index, name in enumerate(parts)
                if index == len(parts) - 1 or len(children[parts[:index + 1]]) > 1]
        trimmed[path] = Path(*keep)
    return trimmed


def sequence_name_pattern(filename):
    path = Path(filename)
    number = re.search(r"[0-9]+(?!.*[0-9])", path.stem)
    if not number:
        return None

    width = len(number[0])
    digits = rf"(?:[0-9]{{{width}}}|[1-9][0-9]{{{width},}})"
    prefix = re.escape(path.stem[:number.start()])
    suffix = re.escape(path.stem[number.end():] + path.suffix)
    return re.compile(prefix + digits + suffix, FILENAME_FLAGS)
