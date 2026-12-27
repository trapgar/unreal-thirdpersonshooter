"""Export SK_Rifle (and its reload/fire anims, for reference) to FBX.

Runs in a second, offscreen Unreal editor (headless -run=pythonscript crashes on skeletal-mesh export):

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

Writes SourceArt/Weapons/Rifle/SK_Rifle.fbx, Weap_Rifle_Reload.fbx, Weap_Rifle_Fire.fbx and SK_Rifle_info.json (sockets, bones).
"""
import json, os, unreal

OUT = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/Rifle"
BASE = "/Game/Items/Weapons/Rifle"
info = {}


def export(obj, name, anim=False):
    task = unreal.AssetExportTask()
    opts = unreal.FbxExportOption()
    opts.set_editor_property("export_morph_targets", False)
    opts.set_editor_property("level_of_detail", False)
    opts.set_editor_property("collision", False)
    for k, v in (("object", obj), ("filename", os.path.join(OUT, name)), ("automated", True),
                 ("replace_identical", True), ("prompt", False), ("options", opts)):
        task.set_editor_property(k, v)
    return unreal.Exporter.run_asset_export_task(task)


try:
    mesh = unreal.load_asset(BASE + "/Mesh/SK_Rifle")
    info["mesh_ok"] = export(mesh, "SK_Rifle.fbx")
    info["sockets"] = {}
    for i in range(mesh.num_sockets()):
        s = mesh.get_socket_by_index(i)
        info["sockets"][str(s.socket_name)] = {
            "bone": str(s.bone_name), "loc": [s.relative_location.x, s.relative_location.y, s.relative_location.z],
            "rot_pyr": [s.relative_rotation.pitch, s.relative_rotation.yaw, s.relative_rotation.roll]}
    mats = []
    for m in mesh.get_editor_property("materials"):
        mi = m.get_editor_property("material_interface")
        mats.append({"slot": str(m.get_editor_property("material_slot_name")), "mat": mi.get_path_name() if mi else None})
    info["materials"] = mats
    for a in ("Weap_Rifle_Reload", "Weap_Rifle_Fire"):
        anim = unreal.load_asset(BASE + "/Animations/" + a)
        info[a] = export(anim, a + ".fbx") if anim else "missing"
except Exception as ex:
    info["error"] = repr(ex)

with open(os.path.join(OUT, "SK_Rifle_info.json"), "w") as f:
    json.dump(info, f, indent=1)
unreal.log("[rifle_export] " + json.dumps(info))
unreal.SystemLibrary.quit_editor()
