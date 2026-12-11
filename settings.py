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
        for name in LAYOUT_FIELDS:
            if not operator.properties.is_property_set(name):
                setattr(operator, name, getattr(preferences, name))


def remember_setup(operator, context, preferences):
    for name in LAYOUT_FIELDS:
        setattr(preferences, name, getattr(operator, name))
    preferences.show_setup = False
    context.preferences.is_dirty = True


class GatherResourcesPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    __annotations__ = layout_properties()

    default_transfer: bpy.props.EnumProperty(
        name="Default Transfer",
        items=[
            ("COPY", "Copy", "Keep the original media and save the updated paths when ready"),
            ("MOVE", "Move", "Ask before saving the relinked blend file and removing the original media"),
        ],
        default="COPY",
    )
    show_setup: bpy.props.BoolProperty(
        name="Show Setup on Next Gather",
        description="Show the setup dialog the next time Gather Resources runs in Copy mode",
        default=True,
    )

    def draw(self, context):
        draw_layout(self.layout, self)
        self.layout.prop(self, "default_transfer")
        self.layout.prop(self, "show_setup")
