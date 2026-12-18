"""Pollinations Lab — textures and HDRIs from prompts.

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


def _status_lines(text, width=44, max_lines=3):
    """Greedy word wrap for the panel status label.

    Blender labels clip instead of wrapping, so long status messages get
    split at word boundaries; a trailing ellipsis marks further loss.
    """
    words = text.split()
    lines, cur = [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if lines and (len(words) > sum(len(l.split()) for l in lines)):
        lines[-1] = lines[-1][: width - 1] + "…"
    return lines or [text[:width]]


class LAB_PT_main(bpy.types.Panel):
    bl_label = "Pollinations Lab"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Pollinations"

    def draw(self, context):
        layout = self.layout
        prefs = context.preferences.addons[__package__].preferences
        scene = context.scene

        # Sign-in: a compact row once connected (guidelines: unobtrusive
        # while in use), a prominent box with the action while not.
        if prefs.api_token:
            row = layout.row(align=True)
            row.label(text="Signed in ✓ — your balance pays", icon="CHECKMARK")
            row.operator("pollinations_lab.signout", text="", icon="X")
        else:
            box = layout.box()
            box.label(text="Not signed in", icon="INFO")
            row = box.row()
            row.operator("pollinations_lab.signin", text="Connect", icon="URL")
            box.label(text="Free models still need sign-in.", icon="BLANK1")

        # Prompt (flat, per the human-interface guidelines for small panels)
        layout.label(text="Prompt", icon="NONE")
        layout.prop(scene, "pollinations_prompt", text="")
        row = layout.row(align=True)
        row.prop(scene, "pollinations_seed", text="Seed")

        # Actions
        col = layout.column(align=True)
        col.enabled = not operators.busy()
        obj = context.active_object
        # .enabled lives on the layout (row), not on operator properties.
        row = col.row()
        row.enabled = bool(obj is not None and obj.type == "MESH")
        row.operator("pollinations_lab.texture", icon="TEXTURE",
                     text="Texture on Selected")
        col.operator("pollinations_lab.hdri", icon="WORLD",
                     text="HDRI World")

        # Status: wrap at word boundaries instead of clipping mid-word.
        status = context.window_manager.pollinations_status
        if status:
            box = layout.box()
            box.scale_y = 0.8
            for i, line in enumerate(_status_lines(status)):
                box.label(text=line, icon="TIME" if i == 0 else "BLANK1")


classes = (
    operators.LAB_OT_signin,
    operators.LAB_OT_signout,
    operators.LAB_OT_texture,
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
