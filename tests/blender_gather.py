"""Run with blender -b --factory-startup --python-exit-code 1 --python tests/blender_gather.py."""
import importlib.util
import os
import struct
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

source = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gather_resources", source / "__init__.py")
gather_resources = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gather_resources
spec.loader.exec_module(gather_resources)


def write_image(path, shade):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes((0, shade))))
        + chunk(b"IEND", b"")
    )
    return path


def load_image(path, name, source=None):
    image = bpy.data.images.load(str(path))
    image.name = name
    if source:
        image.source = source
    image.use_fake_user = True
    return image


def image_strip(scene, files, name, channel=1):
    editor = scene.sequence_editor or scene.sequence_editor_create()
    strips = editor.strips if hasattr(editor, "strips") else editor.sequences
    strip = strips.new_image(name, str(files[0]), channel=channel, frame_start=1)
    for path in files[1:]:
        strip.elements.append(path.name)
    return strip


def path_for(filepath):
    return Path(os.path.normpath(bpy.path.abspath(filepath)))


def within(filepath, directory):
    result = path_for(filepath)
    assert result.is_relative_to(directory), (result, directory)
    return result


def strip_files(strip):
    return [path_for(strip.directory) / element.filename for element in strip.elements]


def test_copy(root):
    initial = root / "sources" / "first"
    sequence_paths = [write_image(initial / f"take{n:04d}_render.png", 20 + n) for n in (5, 6, 8)]
    unrelated = write_image(initial / "take001_render.png", 10)
    sequence = load_image(sequence_paths[0], "Shader sequence", "SEQUENCE")
    material = bpy.data.materials.new("Animated Texture")
    material.use_nodes = True
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = sequence
    node.image_user.frame_duration = 4

    legacy_paths = [write_image(root / "sources" / "legacy" / f"legacy{n}.png", n) for n in (1, 2)]
    legacy = load_image(legacy_paths[0], "Legacy packed first frame")
    legacy.pack()
    legacy.source = "SEQUENCE"
    legacy_paths[0].unlink()

    tiles = [write_image(initial / f"body.{n}.png", n - 1000) for n in (1001, 1012)]
    udim = load_image(tiles[0], "UDIM", "TILED")
    udim.filepath = str(initial / "body.<UDIM>.png")
    udim.tiles.new(1012)
    # A same-prefix tile not in the image's declared tile set.
    extra_tile = write_image(initial / "body.1009.png", 9)

    uv_tiles = [write_image(initial / ("packed_" + n + ".png"), shade)
                for n, shade in (("u1_v1", 3), ("u2_v2", 4))]
    packed_udim = load_image(uv_tiles[0], "Packed UVTILE", "TILED")
    packed_udim.filepath = str(initial / "packed_<UVTILE>.png")
    packed_udim.tiles.new(1012)
    packed_udim.pack()
    for tile in uv_tiles:
        tile.unlink()

    strip = image_strip(bpy.context.scene, sequence_paths, "First image strip")
    scene = bpy.data.scenes.new("Other scene")
    collision_paths = [
        write_image(root / "other" / "sources" / "first" / path.name, 100 + index)
        for index, path in enumerate(sequence_paths)
    ]
    collision = image_strip(scene, collision_paths, "Second image strip")
    missing = image_strip(scene, [sequence_paths[0], initial / "missing.png"], "Missing frame", 2)

    still_a = load_image(write_image(root / "stillA" / "media" / "plate.png", 10), "First still")
    still_b = load_image(write_image(root / "stillB" / "media" / "plate.png", 11), "Second still")
    assert path_for(still_a.filepath).stat().st_size == path_for(still_b.filepath).stat().st_size
    still_data = [path_for(image.filepath).read_bytes() for image in (still_a, still_b)]

    project = root / "copy.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    try:
        bpy.ops.file.gather_resources(folder="../escape")
    except RuntimeError as error:
        assert "relative" in str(error)
    else:
        raise AssertionError("An escaping destination was accepted")
    assert bpy.ops.file.gather_resources(folder="(Footage)/Collected") == {'FINISHED'}
    output = root / "(Footage)" / "Collected"
    sequence_dest = within(sequence.filepath, output)
    for original in sequence_paths:
        assert (sequence_dest.parent / original.name).read_bytes() == original.read_bytes()
    assert not (sequence_dest.parent / unrelated.name).exists()
    assert node.image_user.frame_duration == 4

    legacy_dest = within(legacy.filepath, output)
    assert legacy.source == "SEQUENCE" and not legacy.packed_files
    assert legacy_dest.is_file() and legacy_dest.with_name(legacy_paths[1].name).is_file()

    udim_dest = within(udim.filepath, output)
    assert "<UDIM>" in udim_dest.name
    for original in tiles:
        assert (udim_dest.parent / original.name).read_bytes() == original.read_bytes()
    assert not (udim_dest.parent / extra_tile.name).exists()
    packed_dest = within(packed_udim.filepath, output)
    assert "<UVTILE>" in packed_dest.name and not packed_udim.packed_files
    assert {tile.number for tile in packed_udim.tiles} == {1001, 1012}
    assert all((packed_dest.parent / original.name).is_file() for original in uv_tiles)

    assert strip.directory.startswith("//") and collision.directory.startswith("//")
    for original, destination in zip(sequence_paths, strip_files(strip)):
        assert destination.read_bytes() == original.read_bytes()
    for original, destination in zip(collision_paths, strip_files(collision)):
        assert destination.read_bytes() == original.read_bytes()
    assert path_for(missing.directory) == initial
    assert [within(image.filepath, output).read_bytes()
            for image in (still_a, still_b)] == still_data

    previous = sorted(output.rglob("*.png"))
    assert bpy.ops.file.gather_resources(folder="(Footage)/Collected") == {'FINISHED'}
    assert sorted(output.rglob("*.png")) == previous
    bpy.ops.wm.save_mainfile()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    assert within(bpy.data.images["Shader sequence"].filepath, output).is_file()
    assert all(path.is_file() for path in strip_files(
        next(strip for strip in gather_resources.resources.iter_strips(bpy.context.scene)
             if strip.name == "First image strip")
    ))


def test_move(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    original = write_image(root / "media" / "source.png", 32)
    unrelated = write_image(root / "media" / "unrelated.png", 40)
    image = load_image(original, "Move this")
    missing_path = root / "missing.png"
    missing_path.write_bytes(original.read_bytes())
    missing = load_image(missing_path, "Missing media")
    missing_path.unlink()
    project = root / "move.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))

    assert bpy.ops.file.gather_resources(mode="MOVE") == {'CANCELLED'}
    assert original.is_file() and path_for(image.filepath) == original
    bpy.data.images.remove(missing)

    assert bpy.ops.file.gather_resources(mode="MOVE") == {'FINISHED'}
    assert not original.exists() and unrelated.is_file()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    assert within(bpy.data.images["Move this"].filepath, root / "textures").is_file()
    assert bpy.ops.file.gather_resources(mode="MOVE") == {'FINISHED'}


if __name__ == "__main__":
    gather_resources.register()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "copy").mkdir()
        (root / "move").mkdir()
        test_copy(root / "copy")
        test_move(root / "move")
    print("Gather Resources integration tests passed")
