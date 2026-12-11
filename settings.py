import bpy


LAYOUT_FIELDS = (
    "use_collection_folder", "folder", "retain_hierarchy", "lookup_folder",
    "trim_single_child_folders", "max_path_length",
)


def layout_properties(*, operator=False):
    options = {'SKIP_SAVE'} if operator else set()
    return {
        "use_collection_folder": bpy.props.BoolProperty(
            name="Use Collection Folder",
            description="Put the gathered files in a dedicated folder beside the blend file",
            default=True,
            options=options,
        ),
        "folder": bpy.props.StringProperty(
            name="Collection Folder",
            description="Folder relative to the saved blend file",
            default="textures",
            options=options,
        ),
        "retain_hierarchy": bpy.props.BoolProperty(
            name="Retain Source Hierarchy",
            description="Keep source subfolders. Turn off to gather everything into one directory",
            default=True,
            options=options,
        ),
        "lookup_folder": bpy.props.StringProperty(
            name="Lookup Folder",
            description="Start the hierarchy below the nearest source folder with this name",
            options=options,
        ),
        "trim_single_child_folders": bpy.props.BoolProperty(
            name="Collapse Single-Child Folders",
            description="Keep branching folders and the last source folder, dropping intermediate folders with one child",
            options=options,
        ),
        "max_path_length": bpy.props.IntProperty(
            name="Maximum Path Length",
            description="Full destination path limit in characters. Drop outer source folders as needed",
            default=240,
            min=1,
            max=4096,
            options=options,
        ),
    }


def transfer_property(name, *, operator=False):
    return bpy.props.EnumProperty(
        name=name,
        items=[
            ("COPY", "Copy", "Keep the original media"),
            ("MOVE", "Move", "Save the relinked blend file before removing original media"),
        ],
        default="COPY",
        options={'SKIP_SAVE'} if operator else set(),
    )


def remove_empty_folders_property(*, operator=False):
    return bpy.props.BoolProperty(
        name="Remove Empty Source Folders",
        description="Remove folders that directly held moved files if they are empty after the move",
        default=False,
        options={'SKIP_SAVE'} if operator else set(),
    )


def draw_layout(layout, settings):
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(settings, "use_collection_folder")
    row = layout.row()
    row.enabled = settings.use_collection_folder
    row.prop(settings, "folder")
    layout.prop(settings, "retain_hierarchy")
    column = layout.column()
    column.enabled = settings.retain_hierarchy
    column.prop(settings, "lookup_folder")
    column.prop(settings, "trim_single_child_folders")
    layout.prop(settings, "max_path_length")


def addon_preferences(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def apply_defaults(operator, preferences):
    if preferences is not None:
        for name in (*LAYOUT_FIELDS, "mode", "remove_empty_source_folders"):
            if not operator.properties.is_property_set(name):
                setting = "default_transfer" if name == "mode" else name
                setattr(operator, name, getattr(preferences, setting))


def remember_setup(operator, context, preferences):
    for name in LAYOUT_FIELDS:
        setattr(preferences, name, getattr(operator, name))
    preferences.show_setup = False
    context.preferences.is_dirty = True


class GatherResourcesPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    __annotations__ = layout_properties()

    default_transfer: transfer_property("Default Transfer")
    remove_empty_source_folders: remove_empty_folders_property()
    show_setup: bpy.props.BoolProperty(
        name="Show Setup on Next Gather",
        description="Show the setup dialog the next time Gather Resources runs",
        default=True,
    )

    def draw(self, context):
        draw_layout(self.layout, self)
        self.layout.prop(self, "default_transfer")
        row = self.layout.row()
        row.enabled = self.default_transfer == "MOVE"
        row.prop(self, "remove_empty_source_folders")
        self.layout.prop(self, "show_setup")
