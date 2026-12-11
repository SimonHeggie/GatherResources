import os
import re
from dataclasses import dataclass
from pathlib import Path

import bpy

from .path_logic import FILENAME_FLAGS, sequence_name_pattern


def absolute_path(filepath):
    return Path(os.path.normpath(bpy.path.abspath(filepath)))


@dataclass(frozen=True)
class MediaFile:
    path: Path
    packed: object = None

    def available(self):
        return self.packed is not None or self.path.is_file()


@dataclass
class Resource:
    owner: object
    attribute: str
    path: Path
    files: list[MediaFile]
    grouped: bool = False
    is_image: bool = False
    sequence: bool = False

    @property
    def label(self):
        return self.owner.name

    def filename_pattern(self, filename):
        if self.sequence:
            return sequence_name_pattern(filename)
        if self.is_image and self.owner.source == "TILED":
            pattern = re.escape(filename)
            pattern = pattern.replace(re.escape("<UDIM>"), r"[1-9][0-9]{3,}")
            pattern = pattern.replace(re.escape("<UVTILE>"), r"u[0-9]+_v[0-9]+")
            return re.compile(pattern, FILENAME_FLAGS)
        return None

    def relink(self, destination, files):
        relative = bpy.path.relpath(str(destination))
        if self.attribute == "directory":
            relative += "" if relative.endswith(("/", "\\")) else os.sep

        unpacked = self.is_image and bool(self.owner.packed_files)
        if unpacked:
            source = self.owner.source
            # Older projects can contain a packed first frame on a sequence.
            # Blender only allows removing the packed bytes in File mode.
            if source == "SEQUENCE":
                self.owner.source = "FILE"
            try:
                self.owner.unpack(method="REMOVE")
            finally:
                if source == "SEQUENCE":
                    self.owner.source = source

        changed = getattr(self.owner, self.attribute) != relative
        if changed:
            setattr(self.owner, self.attribute, relative)
        if self.attribute == "directory":
            names = {media.path.name: path.name for media, path in zip(self.files, files)}
            for element in self.owner.elements:
                filename = names[element.filename]
                if element.filename != filename:
                    element.filename = filename
                    if element.filename != filename:
                        raise ValueError(f"Blender could not store the strip filename {filename}")
                    changed = True
        if absolute_path(getattr(self.owner, self.attribute)) != destination:
            raise ValueError(f"Blender could not store the destination {relative}")
        if self.is_image and (changed or unpacked):
            self.owner.reload()
        return changed or unpacked


def sequence_files(first_path, packed):
    """Match Blender's final frame number and its minimum zero padding."""
    pattern = sequence_name_pattern(first_path.name)
    if pattern is None:
        return [MediaFile(first_path, packed.get(first_path))]

    paths = {first_path}
    siblings = set(packed)
    if first_path.parent.is_dir():
        siblings.update(first_path.parent.iterdir())
    for path in siblings:
        if pattern.fullmatch(path.name):
            if path.parent == first_path.parent and (path in packed or path.is_file()):
                paths.add(path)
    return [MediaFile(path, packed.get(path)) for path in sorted(paths)]


def tiled_files(image, path, packed):
    template = path.name
    if "<UDIM>" not in template and "<UVTILE>" not in template:
        # Blender can also have a concrete tile as the stored image path.
        tile_numbers = {str(tile.number) for tile in image.tiles}
        tokens = [match for match in re.finditer(r"[0-9]+", path.stem) if match[0] in tile_numbers]
        uv_token = re.search(r"u[0-9]+_v[0-9]+", path.stem)
        if uv_token:
            template = template[:uv_token.start()] + "<UVTILE>" + template[uv_token.end():]
        elif tokens:
            token = tokens[-1]
            template = template[:token.start()] + "<UDIM>" + template[token.end():]
        else:
            raise ValueError(f"No tile number or UDIM token in {path.name}")

    packed_tiles = {entry.tile_number: entry.packed_file for entry in image.packed_files}
    files = []
    for tile in image.tiles:
        index = tile.number - 1001
        filename = template.replace("<UDIM>", str(tile.number))
        filename = filename.replace("<UVTILE>", f"u{index % 10 + 1}_v{index // 10 + 1}")
        tile_path = path.with_name(filename)
        files.append(MediaFile(tile_path, packed_tiles.get(tile.number, packed.get(tile_path))))
    return path.with_name(template), files


def image_resource(image):
    path = absolute_path(image.filepath)
    packed = {
        absolute_path(entry.filepath): entry.packed_file
        for entry in image.packed_files
    }
    if image.source == "SEQUENCE":
        files = sequence_files(path, packed)
    elif image.source == "TILED":
        path, files = tiled_files(image, path, packed)
    else:
        files = [MediaFile(path, next(iter(packed.values()), None))]
    return Resource(
        image, "filepath", path, files,
        grouped=image.source in {"SEQUENCE", "TILED"},
        is_image=True,
        sequence=image.source == "SEQUENCE",
    )


def iter_strips(scene):
    editor = scene.sequence_editor
    if editor:
        # Blender 4.2 uses sequences_all, later versions use strips_all.
        if hasattr(editor, "strips_all"):
            yield from editor.strips_all
        else:
            yield from editor.sequences_all


def scan_resources():
    resources = []
    problems = []
    for image in bpy.data.images:
        if image.library or image.source not in {"FILE", "SEQUENCE", "TILED", "MOVIE"}:
            continue
        if image.is_dirty or (image.use_multiview and image.views_format == "INDIVIDUAL"):
            problems.append(f"{image.name}: save image edits or gather separate views manually")
            continue
        if image.filepath:
            try:
                resources.append(image_resource(image))
            except (OSError, ValueError) as error:
                problems.append(f"{image.name}: {error}")

    for scene in bpy.data.scenes:
        if scene.library:
            continue
        for strip in iter_strips(scene):
            if strip.type == "MOVIE" and strip.filepath:
                if strip.use_multiview and strip.views_format == "INDIVIDUAL":
                    problems.append(f"{strip.name}: gather separate views manually")
                    continue
                path = absolute_path(strip.filepath)
                resources.append(Resource(strip, "filepath", path, [MediaFile(path)]))
            elif strip.type == "IMAGE" and strip.elements:
                if strip.use_multiview and strip.views_format == "INDIVIDUAL":
                    problems.append(f"{strip.name}: gather separate views manually")
                    continue
                directory = absolute_path(strip.directory or "//")
                filenames = list(dict.fromkeys(element.filename for element in strip.elements))
                if any(not name or Path(name).name != name for name in filenames):
                    problems.append(f"{strip.name}: a strip element has an invalid filename")
                    continue
                files = [MediaFile(directory / name) for name in filenames]
                resources.append(Resource(strip, "directory", directory, files, True))

    for sound in bpy.data.sounds:
        if not sound.library and sound.filepath and not sound.packed_file:
            path = absolute_path(sound.filepath)
            resources.append(Resource(sound, "filepath", path, [MediaFile(path)]))

    for cache in bpy.data.cache_files:
        if not cache.library and cache.filepath:
            path = absolute_path(cache.filepath)
            files = sequence_files(path, {}) if cache.is_sequence else [MediaFile(path)]
            resources.append(Resource(cache, "filepath", path, files, grouped=cache.is_sequence, sequence=cache.is_sequence))

    return resources, problems
