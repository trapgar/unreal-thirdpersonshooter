"""Import MM_Rifle_Bolt_Cycle_UpperBody into Unreal, key its curves and make AM_MM_Rifle_Bolt_Cycle.

Runs in a second, offscreen Unreal editor (montages can't be made over MCP):

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

The FBX comes from bolt_cycle_anim.py (Blender). The montage plays the sequence on the UpperBody slot, like
AM_MM_Rifle_Grenade_Throw, with Weapons_Rifle_Bolt_01 played at the pull (frame 13) and the push (frame 22). Curves (frame, value) at 30 fps:
  DisableRHandIK - hand_r leaves the gun for the bolt; ik_hand_r already follows it, this just keeps
                   ABP_ItemAnimLayersBase's right-hand IK out of the way.
"""
import unreal

SRC = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/Anims/MM_Rifle_Bolt_Cycle_UpperBody.fbx"
DEST = "/Game/Characters/Heroes/Mannequin/Animations/Actions"
NAME = "MM_Rifle_Bolt_Cycle_UpperBody"
MONTAGE = "AM_MM_Rifle_Bolt_Cycle"
SLOT = "UpperBody"
BLEND_IN, BLEND_OUT = 0.25, 0.2   # frame 0 is the idle pose; the long blend-in eases the hand to the knob when the close half starts mid-montage
SKELETON = "/Game/Characters/Heroes/Mannequin/Meshes/SK_Mannequin"
FPS = 30.0
CURVES = {
    "DisableRHandIK": [(0, 0.0), (2, 0.0), (4, 1.0), (33, 1.0), (35, 0.0), (40, 0.0)],
}
# Montage sounds (frame, sound): the bolt pulled back, then run home.
BOLT_SOUND = "/Game/Audio/Sounds/Weapons/Rifle/Weapons_Rifle_Bolt_01"
SOUNDS = [(13, BOLT_SOUND), (22, BOLT_SOUND)]
QUIT = True

try:
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", False)
    ui.set_editor_property("import_animations", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    ui.set_editor_property("skeleton", unreal.load_asset(SKELETON))
    ad = ui.get_editor_property("anim_sequence_import_data")
    ad.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    ad.set_editor_property("remove_redundant_keys", False)
    t = unreal.AssetImportTask()
    for k, v in (("filename", SRC), ("destination_path", DEST), ("destination_name", NAME),
                 ("automated", True), ("replace_existing", True), ("save", True), ("options", ui)):
        t.set_editor_property(k, v)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])

    seq = unreal.load_asset(DEST + "/" + NAME)
    lib = unreal.AnimationLibrary
    FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
    for name, keys in CURVES.items():
        if lib.does_curve_exist(seq, name, FLOAT):
            lib.remove_curve(seq, name, False)
        lib.add_curve(seq, name, FLOAT, False)
        lib.add_float_curve_keys(seq, name, [f / FPS for f, _ in keys], [v for _, v in keys])
    unreal.EditorAssetLibrary.save_loaded_asset(seq, False)

    # montage: create it once. A re-import replaces the sequence in place, so an existing montage still points at it.
    # (Don't retarget a montage to a different sequence: its section keeps the old LinkedSequence. And a montage
    # deleted in this session can't be recreated under the same name, so never delete-and-recreate here.)
    path = DEST + "/" + MONTAGE
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mon = unreal.load_asset(path)
    else:
        fac = unreal.AnimMontageFactory()
        fac.set_editor_property("source_animation", seq)
        mon = unreal.AssetToolsHelpers.get_asset_tools().create_asset(MONTAGE, DEST, unreal.AnimMontage, fac)
    tracks = mon.get_editor_property("slot_anim_tracks")
    tr = tracks[0]
    tr.set_editor_property("slot_name", SLOT)
    mon.set_editor_property("slot_anim_tracks", [tr])
    for prop, secs in (("blend_in", BLEND_IN), ("blend_out", BLEND_OUT)):
        b = mon.get_editor_property(prop); b.set_editor_property("blend_time", secs)
        mon.set_editor_property(prop, b)
    if lib.is_valid_anim_notify_track_name(mon, "Sounds"):
        lib.remove_animation_notify_track(mon, "Sounds")
    lib.add_animation_notify_track(mon, "Sounds")
    for frame, sound_path in SOUNDS:
        n = lib.add_animation_notify_event(mon, "Sounds", frame / FPS, unreal.AnimNotify_PlaySound)
        n.set_editor_property("sound", unreal.load_asset(sound_path))
    unreal.EditorAssetLibrary.save_loaded_asset(mon, False)
    unreal.log("[bolt_import] %s len=%.3f curves=%s | %s slot=%s len=%.3f" % (
        seq.get_path_name(), seq.get_play_length(),
        [str(n) for n in lib.get_animation_curve_names(seq, FLOAT)],
        mon.get_path_name(), mon.get_editor_property("slot_anim_tracks")[0].get_editor_property("slot_name"),
        mon.get_play_length()))
except Exception as e:
    unreal.log_error("[bolt_import] failed: %r" % e)
if QUIT:
    unreal.SystemLibrary.quit_editor()
