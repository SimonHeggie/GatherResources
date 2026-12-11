# SPDX-FileCopyrightText: 2024-2026 Simon Heggie
# SPDX-License-Identifier: GPL-3.0-or-later

import filecmp
from errno import EEXIST, ENOTEMPTY
from pathlib import Path

import bpy

from .path_logic import collection_folders, lookup_folder_name
from .resources import absolute_path, scan_resources
from .settings import (
    GatherResourcesPreferences, LAYOUT_FIELDS, addon_preferences, apply_defaults, draw_cleanup,
    draw_layout, layout_properties, remember_setup, remove_empty_folders_property,
    remove_empty_parents_property, transfer_property,
)
from .transfer import DestinationPlanner, copy_media, destination_root, file_signature


class GatherResourcesOperator(bpy.types.Operator):
    bl_idname = "file.gather_resources"
    bl_label = "Gather Resources"
    bl_description = "Collect and relink project media. Shift-click to edit the saved settings"
    bl_options = set()
    __annotations__ = layout_properties(operator=True)

    mode: transfer_property("Transfer", operator=True)
    remove_empty_source_folders: remove_empty_folders_property(operator=True)
    remove_empty_parents: remove_empty_parents_property(operator=True)
    setup: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if not bpy.data.filepath:
            self.report({'ERROR'}, "Save your .blend file first")
            return {'CANCELLED'}
        preferences = addon_preferences(context)
        apply_defaults(self, preferences)
        self.setup = bool(event.shift or (preferences is not None and preferences.show_setup))
        if self.setup:
            return context.window_manager.invoke_props_dialog(self, width=460)
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "mode", expand=True)
        draw_layout(layout, self)
        if self.mode == "MOVE":
            layout.separator()
            draw_cleanup(layout, self)
            layout.label(text="Saves the new paths before removing originals.", icon="INFO")

    def execute(self, context):
        preferences = addon_preferences(context)
        apply_defaults(self, preferences)
        if self.setup and preferences is not None:
            try:
                collection_location(self)
            except (OSError, ValueError) as error:
                self.report({'ERROR'}, str(error))
                return {'CANCELLED'}
            remember_setup(self, context, preferences)
        if self.mode == "MOVE":
            return gather(self, context, moving=True)
        values = {name: getattr(self, name) for name in LAYOUT_FIELDS}
        try:
            with context.temp_override(**workspace_editor(context)):
                return bpy.ops.file.gather_resources_copy('EXEC_DEFAULT', True, **values)
        except RuntimeError as error:
            self.report({'ERROR'}, str(error).removeprefix("Error: ").strip())
            return {'CANCELLED'}


class GatherResourcesCopyOperator(bpy.types.Operator):
    bl_idname = "file.gather_resources_copy"
    bl_label = "Gather Resources"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}
    __annotations__ = layout_properties(operator=True)

    def draw(self, context):
        draw_layout(self.layout, self)

    def execute(self, context):
        return gather(self, context, moving=False)


def workspace_editor(context):
    """Give a Copy from the global File menu an editor for the redo panel."""
    if bpy.app.background or not context.window or (context.area and context.area.type != 'TOPBAR'):
        return {}

    editors = {'VIEW_3D', 'NODE_EDITOR', 'SEQUENCE_EDITOR', 'IMAGE_EDITOR', 'CLIP_EDITOR'}
    areas = [area for area in context.window.screen.areas if area.type in editors]
    if not areas:
        return {}
    area = max(areas, key=lambda item: item.width * item.height)
    region = next((item for item in area.regions if item.type == 'WINDOW'), None)
    if region is None:
        return {}
    return {"area": area, "region": region}


def prune_empty_source_folders(folders, protected, *, include_parents):
    removed = 0
    for folder in sorted(folders, key=lambda path: (-len(path.parts), str(path))):
        while folder not in protected and folder != folder.parent:
            try:
                if folder.resolve() != folder:
                    break
                folder.rmdir()
            except FileNotFoundError:
                break
            except OSError as error:
                if error.errno not in {ENOTEMPTY, EEXIST}:
                    print(f"Gather Resources: Source folder kept: {folder}: {error}")
                break
            removed += 1
            if not include_parents:
                break
            folder = folder.parent
    return removed


def collection_location(operator):
    if not bpy.data.filepath:
        raise ValueError("Save your .blend file first")

    project = absolute_path(bpy.data.filepath)
    root = destination_root(project.parent, operator.folder) if operator.use_collection_folder else project.parent
    lookup_name = lookup_folder_name(operator.lookup_folder) if operator.retain_hierarchy else ""
    return project, root, lookup_name


def gather(operator, context, *, moving):
    try:
        project, root, lookup_name = collection_location(operator)
        resources, problems = scan_resources()
        folders = collection_folders(
            resources, project.parent, root, operator.retain_hierarchy,
            operator.trim_single_child_folders, lookup_name,
        )
    except (OSError, ValueError) as error:
        operator.report({'ERROR'}, str(error))
        return {'CANCELLED'}

    planner = DestinationPlanner(project.parent, root, folders, operator.max_path_length)
    if moving and bpy.data.libraries:
        operator.report({'WARNING'}, "Move requires a project without linked libraries. Use Copy for this project.")
        return {'CANCELLED'}

    ready = []
    originals = {}
    missing = set()
    copied = 0
    filecmp.clear_cache()
    wm = context.window_manager
    wm.progress_begin(0, max(1, len(resources)))
    try:
        for index, resource in enumerate(resources, 1):
            wm.progress_update(index)
            unavailable = [media.path for media in resource.files if not media.available()]
            if unavailable or not resource.files:
                missing.update(unavailable or [resource.path])
                continue
            try:
                target, destinations, pattern = planner.choose(resource)
                for media, destination in zip(resource.files, destinations):
                    source = media.path
                    if moving and media.packed is None and source != destination:
                        if not source.is_symlink() and source != project:
                            originals.setdefault(source, (destination, file_signature(source)))
                    copied += copy_media(media, destination, project.parent)
                planner.reserve(target, destinations, pattern)
                ready.append((resource, target, destinations))
            except (OSError, ValueError) as error:
                problems.append(f"{resource.label}: {error}")
    finally:
        wm.progress_end()

    for path in sorted(missing):
        print(f"Gather Resources: File not found: {path}")
    for problem in problems:
        print(f"Gather Resources: {problem}")

    if moving and (missing or problems):
        operator.report({'WARNING'}, f"Move stopped. Originals kept. {len(missing)} missing, {len(problems)} skipped or failed.")
        return {'CANCELLED'}

    relinked = 0
    for resource, target, destinations in ready:
        try:
            relinked += resource.relink(target, destinations)
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Gather Resources: {resource.label}: {error}")
            problems.append(str(error))

    if moving and problems:
        operator.report({'WARNING'}, "A relink failed. Original files were kept.")
        return {'CANCELLED'}

    if moving and (relinked or originals):
        try:
            result = bpy.ops.wm.save_mainfile()
            if "FINISHED" not in result or not project.is_file():
                raise OSError(f"Could not save {project}")
        except (OSError, RuntimeError) as error:
            operator.report({'ERROR'}, f"Original files kept. {error}")
            return {'CANCELLED'}

        referenced = {
            absolute_path(path).resolve()
            for path in bpy.utils.blend_paths(absolute=True, packed=True)
            if path
        }
        collected = {path.resolve() for _, _, destinations in ready for path in destinations}
        filecmp.clear_cache()
        removed = 0
        vacated = set()
        for source, (destination, signature) in originals.items():
            try:
                resolved = source.resolve()
                if resolved in referenced or resolved in collected:
                    continue
                if file_signature(source) != signature or not filecmp.cmp(source, destination, shallow=False):
                    raise OSError("Source or destination changed after collecting")
                source.unlink()
                removed += 1
                vacated.add(source.parent)
            except OSError as error:
                print(f"Gather Resources: Original kept: {source}: {error}")
        kept = len(originals) - removed
        message = f"Gathered {copied} files, relinked {relinked}, removed {removed} originals, kept {kept}."
        if operator.remove_empty_source_folders:
            count = prune_empty_source_folders(
                vacated, {project.parent, root, Path.home()}, include_parents=operator.remove_empty_parents,
            )
            message += f" Removed {count} empty source folders."
        operator.report({'WARNING'} if kept else {'INFO'}, message)
        return {'FINISHED'}

    if not ready:
        operator.report({'WARNING'} if missing or problems else {'INFO'},
                    f"No resources gathered. {len(missing)} missing, {len(problems)} skipped or failed.")
        return {'CANCELLED'}
    operator.report({'WARNING'} if missing or problems else {'INFO'},
                f"Gathered {copied} files, relinked {relinked}, {len(missing)} missing, {len(problems)} skipped or failed.")
    return {'FINISHED'}


def menu_func(self, context):
    layout = self.layout
    layout.operator_context = 'INVOKE_DEFAULT'
    layout.operator(GatherResourcesOperator.bl_idname)


classes = (GatherResourcesPreferences, GatherResourcesCopyOperator, GatherResourcesOperator)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_external_data.prepend(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_external_data.remove(menu_func)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
