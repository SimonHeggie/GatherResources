# SPDX-FileCopyrightText: 2024-2026 Simon Heggie
# SPDX-License-Identifier: GPL-3.0-or-later

import filecmp

import bpy

from .resources import absolute_path, scan_resources
from .transfer import choose_destination, copy_media, destination_root, file_signature


class GatherResourcesOperator(bpy.types.Operator):
    bl_idname = "file.gather_resources"
    bl_label = "Gather Resources"
    bl_description = "Collect project media into a folder beside the saved blend file"

    folder: bpy.props.StringProperty(
        name="Destination Folder",
        description="Folder relative to the current blend file",
        default="textures",
    )
    mode: bpy.props.EnumProperty(
        name="Transfer",
        items=[
            ("COPY", "Copy", "Keep the original media"),
            ("MOVE", "Move", "Save the relinked blend file, then remove the original media"),
        ],
        default="COPY",
        options={'SKIP_SAVE'},
    )

    def invoke(self, context, event):
        if not bpy.data.filepath:
            self.report({'ERROR'}, "Save your .blend file first")
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "folder")
        layout.prop(self, "mode", expand=True)
        if self.mode == "MOVE":
            layout.label(text="Saves this .blend before removing source files.", icon="INFO")
            layout.label(text="Other projects may still reference those originals.")

    def execute(self, context):
        if not bpy.data.filepath:
            self.report({'ERROR'}, "Save your .blend file first")
            return {'CANCELLED'}

        project = absolute_path(bpy.data.filepath)
        try:
            root = destination_root(project.parent, self.folder)
            resources, problems = scan_resources()
        except (OSError, ValueError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}

        moving = self.mode == "MOVE"
        if moving and bpy.data.libraries:
            self.report({'WARNING'}, "Move requires a project without linked libraries. Use Copy for this project.")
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
                    target, destinations = choose_destination(resource, root)
                    for media, destination in zip(resource.files, destinations):
                        source = media.path
                        if moving and media.packed is None and not source.is_relative_to(root):
                            if not source.is_symlink() and source != project:
                                originals.setdefault(source, (destination, file_signature(source)))
                        copied += copy_media(media, destination, root)
                    ready.append((resource, target))
                except (OSError, ValueError) as error:
                    problems.append(f"{resource.label}: {error}")
        finally:
            wm.progress_end()

        for path in sorted(missing):
            print(f"Gather Resources: File not found: {path}")
        for problem in problems:
            print(f"Gather Resources: {problem}")

        if moving and (missing or problems):
            self.report({'WARNING'}, f"Move stopped. Originals kept. {len(missing)} missing, {len(problems)} skipped or failed.")
            return {'CANCELLED'}

        relinked = 0
        for resource, target in ready:
            try:
                relinked += resource.relink(target)
            except (OSError, RuntimeError, ValueError) as error:
                print(f"Gather Resources: {resource.label}: {error}")
                problems.append(str(error))

        if moving and problems:
            self.report({'WARNING'}, "A relink failed. Original files were kept.")
            return {'CANCELLED'}

        removed = 0
        if moving and (relinked or originals):
            try:
                result = bpy.ops.wm.save_mainfile()
                if "FINISHED" not in result or not project.is_file():
                    raise OSError(f"Could not save {project}")
            except (OSError, RuntimeError) as error:
                self.report({'ERROR'}, f"Original files kept. {error}")
                return {'CANCELLED'}

            referenced = {
                absolute_path(path).resolve()
                for path in bpy.utils.blend_paths(absolute=True, packed=True)
                if path
            }
            collected_root = root.resolve()
            filecmp.clear_cache()
            for source, (destination, signature) in originals.items():
                try:
                    resolved = source.resolve()
                    if resolved in referenced or resolved.is_relative_to(collected_root):
                        continue
                    if file_signature(source) != signature or not filecmp.cmp(source, destination, shallow=False):
                        raise OSError("Source or destination changed after collecting")
                    source.unlink()
                    removed += 1
                except OSError as error:
                    print(f"Gather Resources: Original kept: {source}: {error}")
            kept = len(originals) - removed
            message = f"Gathered {copied} files, relinked {relinked}, removed {removed} originals, kept {kept}."
            self.report({'WARNING'} if kept else {'INFO'}, message)
            return {'FINISHED'}

        if not ready:
            self.report({'WARNING'} if missing or problems else {'INFO'},
                        f"No resources gathered. {len(missing)} missing, {len(problems)} skipped or failed.")
            return {'CANCELLED'}
        self.report({'WARNING'} if missing or problems else {'INFO'},
                    f"Gathered {copied} files, relinked {relinked}, {len(missing)} missing, {len(problems)} skipped or failed.")
        return {'FINISHED'}


def menu_func(self, context):
    self.layout.operator_context = 'INVOKE_DEFAULT'
    self.layout.operator(GatherResourcesOperator.bl_idname)


def register():
    bpy.utils.register_class(GatherResourcesOperator)
    bpy.types.TOPBAR_MT_file_external_data.prepend(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_external_data.remove(menu_func)
    bpy.utils.unregister_class(GatherResourcesOperator)
