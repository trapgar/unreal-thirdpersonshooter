"""Import MM_Rifle_Grab_Item_L_SpineLeftArm into Unreal and add its gameplay curves.

Runs in the Unreal editor's Python, with no other editor holding the asset (it replaces it):

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

The FBX comes from grab_item_anim.py (Blender). Curves (frame, value) at 30 fps:
  DisableLHandIK / DisableLeftHandPoseOverride - hand the left hand to the animation (no weapon IK).
  GrabReachAlpha - UBoundAnimInstance turns the spine and IKs hand_l toward the reach target by this weight.
"""
import unreal

SRC = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Mannequin/Anims/MM_Rifle_Grab_Item_L_SpineLeftArm.fbx"
DEST = "/Game/Characters/Heroes/Mannequin/Animations/Actions"
NAME = "MM_Rifle_Grab_Item_L_SpineLeftArm"
SKELETON = "/Game/Characters/Heroes/Mannequin/Meshes/SK_Mannequin"
FPS = 30.0
CURVES = {
    "DisableLHandIK": [(0, 0.0), (2, 0.0), (5, 1.0), (40, 1.0), (44, 0.0), (48, 0.0)],
    "DisableLeftHandPoseOverride": [(0, 0.0), (2, 0.0), (5, 1.0), (40, 1.0), (44, 0.0), (48, 0.0)],
    "GrabReachAlpha": [(0, 0.0), (7, 0.0), (16, 1.0), (25, 1.0), (34, 0.0), (48, 0.0)],
}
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
    unreal.log("[grab_import] %s len=%.3f curves=%s" % (
        seq.get_path_name(), seq.get_play_length(),
        [str(n) for n in lib.get_animation_curve_names(seq, FLOAT)]))
except Exception as e:
    unreal.log_error("[grab_import] failed: %r" % e)
if QUIT:
    unreal.SystemLibrary.quit_editor()
