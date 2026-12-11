# SPDX-FileCopyrightText: 2024-2026 Simon Heggie
# SPDX-License-Identifier: GPL-3.0-or-later

import filecmp

import bpy

from .path_logic import collection_folders
from .resources import absolute_path, scan_resources
from .settings import (
    GatherResourcesPreferences, LAYOUT_FIELDS, addon_preferences, apply_defaults, draw_layout,
    layout_properties, remember_setup,
)
from .transfer import DestinationPlanner, copy_media, destination_root, file_signature


class GatherResourcesOperator(bpy.types.Operator):
    bl_idname = "file.gather_resources"
    bl_label = "Gather Resources"
    bl_description = "Copy project media and relink it to the gathered files"
    bl_options = {'REGISTER', 'UNDO'}
    __annotations__ = layout_properties(operator=True)

    setup: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if not bpy.data.filepath:
            self.report({'ERROR'}, "Save your .blend file first")
            return {'CANCELLED'}
        preferences = addon_preferences(context)
        apply_defaults(self, preferences)
        if invoke_in_workspace(self, context):
            return {'CANCELLED'}
        if preferences is not None and preferences.show_setup:
            self.setup = True
            return context.window_manager.invoke_props_dialog(self, width=460)
        return self.execute(context)

    def draw(self, context):
        draw_layout(self.layout, self)

    def execute(self, context):
        apply_defaults(self, addon_preferences(context))
        return gather(self, context, moving=False)


class MoveResourcesOperator(bpy.types.Operator):
    bl_idname = "file.gather_resources_move"
    bl_label = "Move Resources"
    bl_description = "Save the relinked blend file, then remove the original media"
    bl_options = set()
    __annotations__ = layout_properties(operator=True)

    def invoke(self, context, event):
        if not bpy.data.filepath:
            self.report({'ERROR'}, "Save your .blend file first")
            return {'CANCELLED'}
        apply_defaults(self, addon_preferences(context))
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        draw_layout(self.layout, self)
        self.layout.separator()
        self.layout.label(text="Saves this .blend before removing source files.", icon="INFO")
        self.layout.label(text="Other projects may still reference those originals.")

    def execute(self, context):
        apply_defaults(self, addon_preferences(context))
        return gather(self, context, moving=True)


def invoke_in_workspace(operator, context):
    """Give operations started from the global File menu an editor for the redo panel."""
    if bpy.app.background or not context.window or (context.area and context.area.type != 'TOPBAR'):
        return False

    window = context.window
    screen = window.screen
    areas = [area for area in screen.areas if area.type in {'VIEW_3D', 'NODE_EDITOR', 'SEQUENCE_EDITOR', 'IMAGE_EDITOR', 'CLIP_EDITOR'}]
    if not areas:
        return False
    area = max(areas, key=lambda item: item.width * item.height)
    region = next((region for region in area.regions if region.type == 'WINDOW'), None)
    if region is None:
        return False
    values = {name: getattr(operator, name) for name in LAYOUT_FIELDS if operator.properties.is_property_set(name)}

    def invoke():
        if window in list(bpy.context.window_manager.windows) and window.screen == screen and area in list(screen.areas):
            with bpy.context.temp_override(window=window, area=area, region=region):
                bpy.ops.file.gather_resources('INVOKE_DEFAULT', **values)

    # Run after the menu operator closes so Blender registers a top-level undo step.
    bpy.app.timers.register(invoke)
    return True


def gather(operator, context, *, moving):
    if not bpy.data.filepath:
        operator.report({'ERROR'}, "Save your .blend file first")
        return {'CANCELLED'}

    project = absolute_path(bpy.data.filepath)
    try:
        root = destination_root(project.parent, operator.folder) if operator.use_collection_folder else project.parent
        resources, problems = scan_resources()
        folders = collection_folders(
            resources, project.parent, root, operator.retain_hierarchy,
            operator.trim_single_child_folders, operator.lookup_folder,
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

    removed = 0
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
        for source, (destination, signature) in originals.items():
            try:
                resolved = source.resolve()
                if resolved in referenced or resolved in collected:
                    continue
                if file_signature(source) != signature or not filecmp.cmp(source, destination, shallow=False):
                    raise OSError("Source or destination changed after collecting")
                source.unlink()
                removed += 1
            except OSError as error:
                print(f"Gather Resources: Original kept: {source}: {error}")
        kept = len(originals) - removed
        message = f"Gathered {copied} files, relinked {relinked}, removed {removed} originals, kept {kept}."
        operator.report({'WARNING'} if kept else {'INFO'}, message)
        return {'FINISHED'}

    if not moving and operator.setup:
        preferences = addon_preferences(context)
        if preferences is not None:
            remember_setup(operator, context, preferences)
        operator.setup = False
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
    preferences = addon_preferences(context)
    if preferences is not None and preferences.default_transfer == "MOVE":
        layout.operator(MoveResourcesOperator.bl_idname, text="Gather Resources (Move)")
        layout.operator(GatherResourcesOperator.bl_idname, text="Copy Resources")
    else:
        layout.operator(GatherResourcesOperator.bl_idname)
        layout.operator(MoveResourcesOperator.bl_idname)


classes = (GatherResourcesPreferences, GatherResourcesOperator, MoveResourcesOperator)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_external_data.prepend(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_external_data.remove(menu_func)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
