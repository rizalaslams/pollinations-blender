"""Pollinations Lab — textures, reference images and HDRIs from prompts.

A Blender extension for quest #22484. Sign in with Pollinations (device
flow, your own balance); every render request runs on a thread so Blender
stays responsive.
"""

import bpy

from . import operators


class LAB_AddonPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    api_token: bpy.props.StringProperty(
        name="Access token",
        description="Pollinations token from device-flow sign-in. Stored locally, sent only to gen.pollinations.ai",
        subtype="PASSWORD",
        default="",
    )

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.prop(self, "api_token")
        if self.api_token:
            row.operator("pollinations_lab.signout", text="Sign out", icon="X")
        box = layout.box()
        box.label(text="Free default path: flux frames + tts-1 voice", icon="CHECKMARK")
        box.label(text="Signed-in users spend their own balance.", icon="NONE")


class LAB_PT_main(bpy.types.Panel):
    bl_label = "Pollinations Lab"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Pollinations"

    def draw(self, context):
        layout = self.layout
        prefs = context.preferences.addons[__package__].preferences
        scene = context.scene

        # Sign-in box
        box = layout.box()
        if prefs.api_token:
            box.label(text="Signed in ✓ — your balance pays", icon="CHECKMARK")
            box.operator("pollinations_lab.signout", text="Sign out", icon="X")
        else:
            box.label(text="Not signed in", icon="INFO")
            row = box.row()
            row.operator("pollinations_lab.signin", text="Connect", icon="URL")
            box.label(text="Free models still need sign-in.", icon="BLANK1")

        # Prompt box
        box = layout.box()
        box.label(text="Prompt", icon="NONE")
        box.prop(scene, "pollinations_prompt", text="")
        row = box.row(align=True)
        row.prop(scene, "pollinations_seed", text="Seed")

        # Actions
        col = layout.column(align=True)
        col.enabled = not operators.busy()
        obj = context.active_object
        col.operator("pollinations_lab.texture", icon="TEXTURE",
                     text="Texture on Selected")
        row = col.row()
        row.enabled = bool(obj is not None)
        col.operator("pollinations_lab.reference", icon="IMAGE_ZDEPTH",
                     text="Reference Image")
        col.operator("pollinations_lab.hdri", icon="WORLD",
                     text="HDRI World")

        # Status
        if context.window_manager.pollinations_status:
            box = layout.box()
            box.scale_y = 0.8
            box.label(text=context.window_manager.pollinations_status[:64], icon="TIME")


classes = (
    operators.LAB_OT_signin,
    operators.LAB_OT_signout,
    operators.LAB_OT_texture,
    operators.LAB_OT_reference,
    operators.LAB_OT_hdri,
    LAB_PT_main,
    LAB_AddonPreferences,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.pollinations_prompt = bpy.props.StringProperty(
        name="Prompt",
        description="What the lab should generate",
        default="weathered bronze knight armor with ornate engravings",
        maxlen=400,
    )
    bpy.types.Scene.pollinations_seed = bpy.props.IntProperty(
        name="Seed", default=1, min=0,
    )
    bpy.types.WindowManager.pollinations_status = bpy.props.StringProperty(
        default="",
    )
    operators.register_timers()


def unregister():
    operators.unregister_timers()
    del bpy.types.WindowManager.pollinations_status
    del bpy.types.Scene.pollinations_seed
    del bpy.types.Scene.pollinations_prompt
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
