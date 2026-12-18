"""Lab operators: sign-in and the three generate actions.

Every network call runs in a daemon thread; results are applied on the main
thread through bpy.app.timers, so Blender stays responsive while the lab
works.
"""

import os
import tempfile
import threading
import time

import bpy

from . import api, auth


# One lab job at a time; a module-level slot keeps the thread/timer pair.
_current = None


class _Job:
    """Runs `work` on a thread; `finish(result)` runs on the main thread."""

    def __init__(self, label, work, finish):
        self.label = label
        self.progress = label + "…"
        self.error = ""
        self.result = None
        self.t0 = time.monotonic()
        self._work = work
        self._finish = finish
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            self.result = self._work()
        except Exception as err:  # surfaced on the main thread by the timer
            self.error = str(err) or err.__class__.__name__

    def start(self):
        global _current
        _current = self
        self._thread.start()
        bpy.app.timers.register(self._poll, first_interval=0.15, persistent=False)

    def _poll(self):
        if self._thread.is_alive():
            self.progress = self._work_progress() or (self.label + "…")
            return 0.15
        if self.error:
            self.report_error(self.error)
            _clear()
            return None
        try:
            self._finish(self.result)
        except Exception as err:
            self.report_error(str(err) or err.__class__.__name__)
        _clear()
        return None

    def _work_progress(self):
        base = getattr(self._work, "progress", "") or (self.label + "…")
        return f"{base} {time.monotonic() - self.t0:0.0f}s"

    def report_error(self, msg):
        self.progress = f"error: {msg[:160]}"
        self.report = True
        wm = bpy.context.window_manager
        wm.pollinations_status = self.progress


def _clear():
    global _current
    _current = None


def _job_status_refresh():
    """Timer hook for panels: mirror the active job progress into the scene."""
    if _current is not None:
        wm = bpy.context.window_manager
        wm.pollinations_status = _current.progress
        window = bpy.context.window
        if window:
            for area in window.screen.areas:
                area.tag_redraw()


def busy():
    return _current is not None


# ---------------------------------------------------------------- sign-in --


class LAB_OT_signin(bpy.types.Operator):
    """Sign in with Pollinations: opens the browser to approve, then stores the token for this machine"""

    bl_idname = "pollinations_lab.signin"
    bl_label = "Sign in with Pollinations"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if busy():
            self.report({"WARNING"}, "The lab is busy.")
            context.window_manager.pollinations_status = "The lab is busy."
            return {"CANCELLED"}
        prefs = context.preferences.addons[__package__].preferences
        try:
            _require_online()
            user_code, url, device_code, interval = auth.device_start()
        except Exception as err:
            self.report({"ERROR"}, f"Sign-in start failed: {err}")
            context.window_manager.pollinations_status = f"Sign-in start failed: {err}"
            return {"CANCELLED"}
        auth.open_browser(url)
        self.report({"INFO"}, f"Approve in your browser — code {user_code}")

        def work():
            import time

            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                state, token = auth.device_poll(device_code)
                work.progress = "waiting for approval…" if state == "pending" else "finishing…"
                if state == "ok":
                    return token
                time.sleep(interval if state != "slow_down" else interval + 2)
            raise RuntimeError("Sign-in timed out after 5 minutes.")

        def finish(token):
            prefs.api_token = token
            wm = context.window_manager
            wm.pollinations_status = "Signed in ✓ — using your own balance."

        _Job("Sign-in", work, finish).start()
        return {"FINISHED"}


class LAB_OT_signout(bpy.types.Operator):
    """Forget the stored Pollinations token on this machine"""

    bl_idname = "pollinations_lab.signout"
    bl_label = "Sign out"

    def execute(self, context):
        prefs = context.preferences.addons[__package__].preferences
        prefs.api_token = ""
        wm = context.window_manager
        wm.pollinations_status = "Signed out."
        return {"FINISHED"}


# ----------------------------------------------------------------- image --


def _token_or_error(context):
    prefs = context.preferences.addons[__package__].preferences
    token = prefs.api_token.strip()
    if not token:
        raise RuntimeError("Not signed in — use Connect first. Free tier requires sign-in.")
    return token


def _require_online():
    """Respect Blender's Allow Online Access privacy toggle."""
    if not bpy.app.online_access:
        raise RuntimeError(
            "Online access is off — enable it in Preferences > Save & Load > Allow Online Access."
        )


def _save_bytes(data, suffix):
    handle, file = tempfile.mkstemp(prefix="pollab_", suffix=suffix)
    with os.fdopen(handle, "wb") as fh:
        fh.write(data)
    return file


def _load_image(file, name):
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.load(file, check_existing=False)
    img.name = name
    return img


class _GenImageJob(_Job):
    def __init__(self, label, prompt, width, height, seed, apply):
        prefs = bpy.context.preferences.addons[__package__].preferences
        token = prefs.api_token.strip()
        token_ok = bool(token)

        def work():
            work.progress = f"rendering {width}×{height}…"
            if not token_ok:
                raise RuntimeError("Not signed in — press Connect first.")
            data, _ct = api.gen_image(prompt, token, width, height, seed)
            work.progress = "saving…"
            return _save_bytes(data, ".png")

        super().__init__(label, work, lambda res: apply(res))
        self._prompt = prompt


# ------------------------------------------------------- texture on mesh --


class LAB_OT_texture(bpy.types.Operator):
    """Generate a seamless texture from the prompt and plug it into the selected object's material"""

    bl_idname = "pollinations_lab.texture"
    bl_label = "Generate Texture on Selected"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def description(cls, _context, _properties):
        return "Generates a tileable image and wires it into the active object's Principled BSDF"

    def execute(self, context):
        obj = context.active_object
        if busy():
            self.report({"WARNING"}, "The lab is busy.")
            context.window_manager.pollinations_status = "The lab is busy."
            return {"CANCELLED"}
        if not obj or obj.type != "MESH":
            self.report({"ERROR"}, "Select a mesh object first.")
            context.window_manager.pollinations_status = "Select a mesh object first."
            return {"CANCELLED"}
        try:
            _require_online()
            _token_or_error(context)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            context.window_manager.pollinations_status = str(err)
            return {"CANCELLED"}
        scene = context.scene
        prompt = f"Flat full-frame surface pattern: {scene.pollinations_prompt}, evenly lit macro, seamless, no objects, no background"
        seed = scene.pollinations_seed

        def apply(file):
            img = _load_image(file, "pollinations_texture")
            img.colorspace_settings.name = "sRGB"
            mat = obj.active_material or bpy.data.materials.new(obj.name)
            obj.active_material = mat
            mat.use_nodes = True
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
                mat.node_tree.links.new(bsdf.outputs["BSDF"], mat.node_tree.nodes["Material Output"].inputs["Surface"])
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = img
            tex.label = "Pollinations Texture"
            tex.interpolation = "Linear"
            tex.extension = "REPEAT"
            links = mat.node_tree.links
            links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            for n in list(mat.node_tree.nodes):
                if n.label == "Pollinations Texture" and n != tex:
                    mat.node_tree.nodes.remove(n)

        _GenImageJob("Texture", prompt, 1024, 1024, seed, apply).start()
        return {"FINISHED"}


# ------------------------------------------------------------ reference --


class LAB_OT_reference(bpy.types.Operator):
    """Generate a reference image and show it in the 3D viewport"""

    bl_idname = "pollinations_lab.reference"
    bl_label = "Add Reference Image"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if busy():
            self.report({"WARNING"}, "The lab is busy.")
            context.window_manager.pollinations_status = "The lab is busy."
            return {"CANCELLED"}
        try:
            _require_online()
            _token_or_error(context)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            context.window_manager.pollinations_status = str(err)
            return {"CANCELLED"}
        scene = context.scene
        prompt = scene.pollinations_prompt
        seed = scene.pollinations_seed + 7

        def apply(file):
            img = _load_image(file, "pollinations_reference")
            img.colorspace_settings.name = "sRGB"
            bpy.ops.object.empty_add(type="IMAGE", align="CURSOR")
            empty = context.active_object
            # Image empties keep the image in object.data; the operator
            # creates it without one, so assign it here.
            empty.data = img
            empty.name = "Ref: " + (img.name[:24])
            empty.empty_display_size = 2.5

        _GenImageJob("Reference", prompt, 1280, 720, seed, apply).start()
        return {"FINISHED"}


# ----------------------------------------------------------------- HDRI --


class LAB_OT_hdri(bpy.types.Operator):
    """Generate an HDRI-style panorama and set it as the world environment"""

    bl_idname = "pollinations_lab.hdri"
    bl_label = "Generate HDRI World"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if busy():
            self.report({"WARNING"}, "The lab is busy.")
            context.window_manager.pollinations_status = "The lab is busy."
            return {"CANCELLED"}
        try:
            _require_online()
            _token_or_error(context)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            context.window_manager.pollinations_status = str(err)
            return {"CANCELLED"}
        scene = context.scene
        base = scene.pollinations_prompt
        prompt = f"Equirectangular 360 degree panorama HDRI: {base}, horizon at the middle, sky above, ground below, seamless horizontal wrap"
        seed = scene.pollinations_seed + 13

        def apply(file):
            img = _load_image(file, "pollinations_hdri")
            img.colorspace_settings.name = "Non-Color"
            world = context.scene.world or bpy.data.worlds.new("World")
            context.scene.world = world
            world.use_nodes = True
            nt = world.node_tree
            env = next((n for n in nt.nodes if n.type == "TEX_ENVIRONMENT"), None)
            if env is None:
                env = nt.nodes.new("ShaderNodeTexEnvironment")
                bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
                if bg is None:
                    bg = nt.nodes.new("ShaderNodeBackground")
                    out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None)
                    if out is None:
                        out = nt.nodes.new("ShaderNodeOutputWorld")
                    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
                nt.links.new(env.outputs["Color"], bg.inputs["Color"])
            env.image = img
            env.label = "Pollinations HDRI"

        _GenImageJob("HDRI", prompt, 1536, 768, seed, apply).start()
        return {"FINISHED"}


# ------------------------------------------------------- status refresh ---

_timer_running = False


def _auto_refresh():
    global _timer_running
    if _timer_running:
        return 1.0
    _timer_running = True
    try:
        _job_status_refresh()
    finally:
        _timer_running = False
    return 1.0


def register_timers():
    if not bpy.app.timers.is_registered(_auto_refresh):
        bpy.app.timers.register(_auto_refresh, first_interval=0.5, persistent=True)


def unregister_timers():
    if bpy.app.timers.is_registered(_auto_refresh):
        bpy.app.timers.unregister(_auto_refresh)


classes = (LAB_OT_signin, LAB_OT_signout, LAB_OT_texture, LAB_OT_reference, LAB_OT_hdri)
