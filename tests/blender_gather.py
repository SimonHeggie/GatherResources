"""Run with blender -b --factory-startup --python-exit-code 1 --python tests/blender_gather.py."""
import importlib.util
import os
import struct
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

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

    assert bpy.ops.file.gather_resources(mode="MOVE", remove_empty_source_folders=True) == {'CANCELLED'}
    assert original.is_file() and path_for(image.filepath) == original
    bpy.data.images.remove(missing)

    assert bpy.ops.file.gather_resources(mode="MOVE") == {'FINISHED'}
    assert not original.exists() and unrelated.is_file()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    assert within(bpy.data.images["Move this"].filepath, root / "textures").is_file()
    assert bpy.ops.file.gather_resources(mode="MOVE") == {'FINISHED'}


def test_layouts(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    original = write_image(root / "duck" / "bee" / "rocket" / "rabbit.png", 50)
    image = load_image(original, "Folder layout")
    project = root / "layout.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    assert bpy.ops.file.gather_resources() == {'FINISHED'}
    assert path_for(image.filepath) == root / "textures" / "duck" / "bee" / "rocket" / "rabbit.png"

    image.filepath = str(original)
    assert bpy.ops.file.gather_resources(folder="Trimmed", trim_single_child_folders=True) == {'FINISHED'}
    assert path_for(image.filepath) == root / "Trimmed" / "rocket" / "rabbit.png"

    sibling = load_image(write_image(root / "duck" / "bee" / "plane" / "cloud.png", 60), "Sibling")
    image.filepath = str(original)
    assert bpy.ops.file.gather_resources(folder="Branched", trim_single_child_folders=True) == {'FINISHED'}
    assert path_for(image.filepath) == root / "Branched" / "bee" / "rocket" / "rabbit.png"
    assert path_for(sibling.filepath) == root / "Branched" / "bee" / "plane" / "cloud.png"

    image.filepath = str(original)
    assert bpy.ops.file.gather_resources(
        folder="Budget",
        max_path_length=len(str(root / "Budget" / "rocket" / "rabbit.png")),
    ) == {'FINISHED'}
    assert path_for(image.filepath) == root / "Budget" / "rocket" / "rabbit.png"

    image.filepath = str(original)
    assert bpy.ops.file.gather_resources(
        folder="Ignored", use_collection_folder=False, lookup_folder="BEE",
    ) == {'FINISHED'}
    assert path_for(image.filepath) == root / "rocket" / "rabbit.png"
    assert not (root / "Ignored").exists()
    assert original.is_file()

    assert bpy.ops.file.gather_resources(mode="MOVE", use_collection_folder=False, retain_hierarchy=False) == {'FINISHED'}
    assert path_for(image.filepath) == root / "rabbit.png"
    assert not (root / "rocket" / "rabbit.png").exists()
    assert original.is_file()


def test_flat_groups(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    a = [write_image(root / "first" / f"shot{n:04d}.png", 10 + n) for n in (1, 2)]
    b = [write_image(root / "second" / f"shot{n:04d}.png", 20 + n) for n in (1, 2)]
    c = [write_image(root / "third" / f"shot{n:04d}.png", 30 + n) for n in (3, 4)]
    seq_a = load_image(a[0], "Sequence A", "SEQUENCE")
    seq_b = load_image(b[0], "Sequence B", "SEQUENCE")
    seq_c = load_image(c[0], "Sequence C", "SEQUENCE")
    strip = image_strip(bpy.context.scene, [b[1], b[0], b[1]], "Reverse strip with repeats")
    tiles = [write_image(root / "tiles" / f"tile.{n}.png", n - 1000) for n in (1001, 1012)]
    tiled = load_image(tiles[0], "UDIM tiles", "TILED")
    tiled.filepath = str(root / "tiles" / "tile.<UDIM>.png")
    tiled.tiles.new(1012)
    still = load_image(write_image(root / "still" / "tile.1001.png", 64), "Conflicting still tile")

    bpy.ops.wm.save_as_mainfile(filepath=str(root / "flat.blend"))
    options = dict(folder="Flat", retain_hierarchy=False)
    assert bpy.ops.file.gather_resources(**options) == {'FINISHED'}
    output = root / "Flat"
    assert all(path.is_file() for path in output.iterdir())
    assert len({path_for(seq.filepath).name for seq in (seq_a, seq_b, seq_c)}) == 3
    for image, originals in ((seq_a, a), (seq_b, b), (seq_c, c)):
        reference = within(image.filepath, output)
        prefix = reference.name.removesuffix(originals[0].name)
        expected = {prefix + path.name for path in originals}
        pattern = gather_resources.path_logic.sequence_name_pattern(reference.name)
        assert {path.name for path in output.iterdir() if pattern.fullmatch(path.name)} == expected
        assert all((output / (prefix + src.name)).read_bytes() == src.read_bytes() for src in originals)

    assert path_for(strip.directory) == output
    assert [path.read_bytes() for path in strip_files(strip)] == [b[1].read_bytes(), b[0].read_bytes(), b[1].read_bytes()]
    still_destination = within(still.filepath, output)
    tile_reference = within(tiled.filepath, output)
    first_tile = tile_reference.with_name(tile_reference.name.replace("<UDIM>", "1001"))
    assert first_tile != still_destination
    assert first_tile.read_bytes() == tiles[0].read_bytes()
    before = set(output.iterdir())
    assert bpy.ops.file.gather_resources(**options) == {'FINISHED'}
    assert set(output.iterdir()) == before


def test_empty_source_folders(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kept_by_default = write_image(root / "Default Template" / "default.png", 1)
    load_image(kept_by_default, "Keep empty by default")
    project = root / "empty-folders.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    assert bpy.ops.file.gather_resources(mode="MOVE") == {'FINISHED'}
    assert not kept_by_default.exists()
    assert kept_by_default.parent.is_dir()

    single = write_image(root / "Parent" / "Leaf" / "single.png", 2)
    ancestor_file = write_image(root / "Direct Parent" / "parent.png", 3)
    descendant_file = write_image(ancestor_file.parent / "Child" / "child.png", 4)
    nonempty = write_image(root / "Keep Media Folder" / "gathered.png", 5)
    unreferenced = nonempty.with_name(".unreferenced")
    unreferenced.write_text("Unrelated project data")
    template = root / "Keep Template"
    template.mkdir()
    for path in (single, ancestor_file, descendant_file, nonempty):
        load_image(path, path.name)
    assert bpy.ops.file.gather_resources(
        mode="MOVE", remove_empty_source_folders=True, remove_empty_parents=False,
    ) == {'FINISHED'}

    assert not single.parent.exists()
    assert single.parent.parent.is_dir()
    assert not ancestor_file.parent.exists()
    assert not nonempty.exists()
    assert unreferenced.read_text() == "Unrelated project data"
    assert kept_by_default.parent.is_dir() and template.is_dir()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    for name in ("single.png", "parent.png", "child.png", "gathered.png"):
        assert within(bpy.data.images[name].filepath, root / "textures").is_file()


def test_empty_parents(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    group = root / "folder"
    source = write_image(group / "pig" / "duck" / "boat.png", 19)
    untouched = group / "Empty Template"
    untouched.mkdir()
    image = load_image(source, "Boat")
    project = root / "parents.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    assert bpy.ops.file.gather_resources(
        mode="MOVE", lookup_folder="duck", remove_empty_source_folders=True,
    ) == {'FINISHED'}
    assert path_for(image.filepath) == root / "textures" / "boat.png"
    assert not (group / "pig").exists()
    assert untouched.is_dir()
    assert project.is_file()


def test_lookup_without_hierarchy(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    matched = write_image(root / "source" / "duck" / "group" / "DuCk" / "shot" / "boat.png", 8)
    unmatched = write_image(root / "source" / "other" / "leaf" / "cloud.png", 9)
    image = load_image(matched, "Lookup match")
    other = load_image(unmatched, "No lookup match")
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "lookup.blend"))

    options = dict(folder="Collected", retain_hierarchy=False, lookup_folder="DUCK")
    assert bpy.ops.file.gather_resources(**options) == {'FINISHED'}
    assert path_for(image.filepath) == root / "Collected" / "shot" / "boat.png"
    assert path_for(other.filepath) == root / "Collected" / "cloud.png"
    before = set((root / "Collected").rglob("*.png"))
    assert bpy.ops.file.gather_resources(**options) == {'FINISHED'}
    assert set((root / "Collected").rglob("*.png")) == before

    image.filepath = str(matched)
    other.filepath = str(unmatched)
    assert bpy.ops.file.gather_resources(folder="Flat", retain_hierarchy=False) == {'FINISHED'}
    assert path_for(image.filepath) == root / "Flat" / "boat.png"
    assert path_for(other.filepath) == root / "Flat" / "cloud.png"


def test_setup_preferences(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    blender_prefs = bpy.context.preferences
    blender_prefs.use_preferences_save = False
    addon = blender_prefs.addons.new()
    addon.module = "gather_resources"
    prefs = addon.preferences
    assert prefs.show_setup and prefs.default_transfer == "COPY"
    assert not prefs.remove_empty_source_folders and prefs.remove_empty_parents
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "preferences.blend"))

    def invoke(shift=False):
        instance = SimpleNamespace(
            properties=SimpleNamespace(is_property_set=lambda name: False),
            execute=lambda context: {'FINISHED'},
        )
        context = SimpleNamespace(
            preferences=blender_prefs,
            window_manager=SimpleNamespace(invoke_props_dialog=lambda operator, width: {'RUNNING_MODAL'}),
        )
        result = gather_resources.GatherResourcesOperator.invoke(instance, context, SimpleNamespace(shift=shift))
        return result, instance

    assert invoke()[0] == {'RUNNING_MODAL'}
    # The chosen settings should be available even when this file has no external media.
    assert bpy.ops.file.gather_resources(
        setup=True, mode="MOVE", folder="Footage", lookup_folder="duck",
        remove_empty_source_folders=True, remove_empty_parents=False,
    ) == {'CANCELLED'}
    assert not prefs.show_setup and prefs.default_transfer == "MOVE"
    assert prefs.folder == "Footage" and prefs.lookup_folder == "duck"
    assert prefs.remove_empty_source_folders and not prefs.remove_empty_parents
    result, operator = invoke()
    assert result == {'FINISHED'} and operator.mode == "MOVE"
    assert operator.folder == "Footage" and not operator.remove_empty_parents
    assert invoke(shift=True)[0] == {'RUNNING_MODAL'}

    prefs.show_setup = True
    assert invoke()[0] == {'RUNNING_MODAL'}
    try:
        bpy.ops.file.gather_resources(setup=True, folder="../invalid")
    except RuntimeError as error:
        assert "relative" in str(error)
    else:
        raise AssertionError("An invalid destination was accepted")
    assert prefs.show_setup and prefs.folder == "Footage"


if __name__ == "__main__":
    gather_resources.register()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name, test in (
            ("copy", test_copy),
            ("move", test_move),
            ("prune", test_empty_source_folders),
            ("parents", test_empty_parents),
            ("layouts", test_layouts),
            ("flat", test_flat_groups),
            ("lookup", test_lookup_without_hierarchy),
            ("preferences", test_setup_preferences),
        ):
            directory = root / name
            directory.mkdir()
            test(directory)
    print("Gather Resources integration tests passed")
