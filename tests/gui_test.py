# GUI E2E under Xvfb: the real event loop runs, so the extension's
# thread+timer async behaves exactly as it does for a human.
# Run: POLLAB_TOKEN=<token> xvfb-run -a blender --python tests/gui_test.py
# The script drives all three operators through the real async path, checks
# results, saves a window screenshot, and quits Blender itself.

import os
import sys
import tempfile
import time

import bpy

FAILS = []
PHASE = {"n": 0}
SCRIPT_START = time.monotonic()
DEADLINE_SECONDS = 240.0  # seconds for the whole run


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" — " + str(detail)) if detail else ""))
    if not ok:
        FAILS.append(name)


def quit_now():
    try:
        bpy.ops.wm.quit_blender()
    except Exception:
        sys.exit(1 if FAILS else 0)


TOKEN = os.environ.get("POLLAB_TOKEN", "")
assert TOKEN, "POLLAB_TOKEN env required"

MOD = "bl_ext.user_default.pollinations_lab"
bpy.ops.preferences.addon_enable(module=MOD)
prefs = bpy.context.preferences.addons[MOD].preferences
prefs.api_token = TOKEN

bpy.ops.mesh.primitive_cube_add(size=2)
cube = bpy.context.active_object

# T0: privacy gate — with online access off (default), the gate must refuse
# with a clear message instead of touching the network.
import importlib
from types import SimpleNamespace

pl = importlib.import_module(MOD)
plo = pl.operators
real_gate = plo._require_online
# T0: force the offline state at module level — the real flag is
# read-only and its saved value depends on the user's preferences.
offline_bpy = SimpleNamespace(app=SimpleNamespace(online_access=False))
real_bpy = plo.bpy
plo.bpy = offline_bpy
try:
    plo._require_online()
    check("online gate refuses offline", False, "no error raised")
except RuntimeError as err:
    check("online gate refuses offline", "Online access" in str(err), str(err)[:70])
finally:
    plo.bpy = real_bpy
# Mock the gate for the happy-path phases (robust in any environment).
plo._require_online = lambda: None

# open the N-sidebar so the window screenshot shows our panel
for area in bpy.context.window.screen.areas:
    if area.type == "VIEW_3D":
        for space in area.spaces:
            if space.type == "VIEW_3D":
                space.show_region_ui = True


def run_op(op):
    """Execute an async operator and return a completion checker via the timer chain."""
    # Split manually: our package module is also named "pollinations_lab",
    # so getattr(bpy.ops, "pollinations_lab.texture") resolves to the module.
    cat, name = op.split(".")
    try:
        res = getattr(getattr(bpy.ops, cat), name)()
    except RuntimeError as err:
        FAILS.append(f"{op}: {err}")
        print(f"FAIL {op}: {err}", flush=True)
        return {"CANCELLED"}
    assert res == {"FINISHED"}, f"{op} returned {res}"


def scene_img_node():
    mat = bpy.context.active_object.active_material
    if mat and mat.use_nodes:
        return next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and len(n.image.pixels) > 0), None)
    return None


def phase_texture():
    run_op("pollinations_lab.texture")  # online access was enabled above
    PHASE["n"] = 1
    PHASE["start"] = time.monotonic()


def phase_reference():
    node = scene_img_node()
    check("texture applied on selected cube", node is not None)
    run_op("pollinations_lab.reference")
    PHASE["n"] = 2
    PHASE["start"] = time.monotonic()


def phase_hdri():
    ref = next((o for o in bpy.data.objects if o.type == "EMPTY" and o.empty_display_type == "IMAGE" and o.data and o.data.size[0] > 0), None)
    check("reference empty holds generated image", ref is not None)
    run_op("pollinations_lab.hdri")
    PHASE["n"] = 3
    PHASE["start"] = time.monotonic()


def phase_render():
    world = bpy.context.scene.world
    env = None
    if world and world.use_nodes:
        env = next((n for n in world.node_tree.nodes if n.type == "TEX_ENVIRONMENT" and n.image and len(n.image.pixels) > 0), None)
    check("world environment HDRI applied", env is not None)

    # sign-out clears the stored token
    bpy.ops.pollinations_lab.signout()
    check("signout clears token", bpy.context.preferences.addons[MOD].preferences.api_token == "")
    prefs.api_token = TOKEN

    # small CPU render as the visual proof the texture is really in the scene
    scene = bpy.context.scene
    scene.render.resolution_x = 320
    scene.render.resolution_y = 320
    scene.render.resolution_percentage = 100
    scene.render.filepath = "/tmp/bl-proof-render.png"
    bpy.ops.render.render()
    rr = bpy.data.images.get("Render Result")
    if rr:
        rr.save_render(filepath=scene.render.filepath)
    check("proof render written", os.path.exists("/tmp/bl-proof-render.png") and os.path.getsize("/tmp/bl-proof-render.png") > 5000)

    # window screenshot for the catalog submission: dismiss the splash,
    # open the N-sidebar, select our tab, and give the panel fresh content
    try:
        bpy.ops.wm.dismiss_splash()
    except Exception:
        pass
    for area in bpy.context.window.screen.areas:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.show_region_ui = True
            try:
                with bpy.context.temp_override(area=area):
                    bpy.ops.wm.context_set_enum(
                        data_path="space_data.active_panel_category",
                        value="Pollinations",
                    )
            except Exception:
                pass
    # re-select the cube (the reference empty stole the active slot)
    for o in bpy.data.objects:
        o.select_set(o == cube)
    bpy.context.view_layer.objects.active = cube
    run_op("pollinations_lab.texture")
    try:
        bpy.ops.screen.screenshot(filepath="/tmp/bl-work/ui-blender.png")
    except Exception as err:
        print("screenshot failed:", err)

    print(f"RESULT {'PASS' if not FAILS else 'FAIL ' + ','.join(FAILS)} ({len(FAILS)} failures)")
    quit_now()


def tick():
    if time.monotonic() - SCRIPT_START > DEADLINE_SECONDS:
        check("total time", False, "global deadline exceeded")
        quit_now()
        return None

    n = PHASE["n"]
    # diagnostics: what does the lab actually look like right now?
    node = scene_img_node()
    lab_files = []
    try:
        lab_files = sorted(os.listdir(tempfile.gettempdir()))
        lab_files = [f for f in lab_files if f.startswith("pollab_")]
    except Exception:
        pass
    wm_status = bpy.context.window_manager.pollinations_status
    print(f"TICK n={n} t={time.monotonic() - PHASE.get('start', time.monotonic()):.0f}s "
          f"node={'yes' if node else 'none'} wm='{wm_status[:60]}' files={len(lab_files)}",
          flush=True)

    if n == 1:
        if scene_img_node() is not None:
            phase_reference()
        elif time.monotonic() - PHASE["start"] > 150:
            check("texture applied on selected cube", False, "timeout")
            quit_now()
            return None
    elif n == 2:
        ref = next((o for o in bpy.data.objects if o.type == "EMPTY" and o.empty_display_type == "IMAGE" and o.data and o.data.size[0] > 0), None)
        if ref is not None:
            phase_hdri()
        elif time.monotonic() - PHASE["start"] > 150:
            check("reference empty holds generated image", False, "timeout")
            quit_now()
            return None
    elif n == 3:
        world = bpy.context.scene.world
        env = None
        if world and world.use_nodes:
            env = next((nx for nx in world.node_tree.nodes if nx.type == "TEX_ENVIRONMENT" and nx.image and len(nx.image.pixels) > 0), None)
        if env is not None:
            phase_render()
            return None
        if time.monotonic() - PHASE["start"] > 150:
            check("world environment HDRI applied", False, "timeout")
            quit_now()
            return None
    return 0.5


import time  # noqa: E402  (used above via module indirection)

phase_texture()
bpy.app.timers.register(tick, first_interval=0.5, persistent=False)
