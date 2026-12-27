"""Export SKM_Rifle straight to FBX, no changes.

Runs in a second, offscreen Unreal editor (headless -run=pythonscript crashes on skeletal-mesh export):

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

Writes SourceArt/Weapons/Rifle/SKM_Rifle.fbx and SKM_Rifle_info.json (skeleton, sockets, materials).
"""
import json, os, unreal

OUT = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons/Rifle"
MESH = "/Game/Items/Weapons/Rifle/Mesh/SKM_Rifle"
info = {}
try:
    mesh = unreal.load_asset(MESH)
    task = unreal.AssetExportTask()
    opts = unreal.FbxExportOption()
    opts.set_editor_property("export_morph_targets", False)
    opts.set_editor_property("level_of_detail", False)
    opts.set_editor_property("collision", False)
    for k, v in (("object", mesh), ("filename", os.path.join(OUT, "SKM_Rifle.fbx")), ("automated", True),
                 ("replace_identical", True), ("prompt", False), ("options", opts)):
        task.set_editor_property(k, v)
    info["export_ok"] = unreal.Exporter.run_asset_export_task(task)
    sk = mesh.get_editor_property("skeleton")
    info["skeleton"] = sk.get_path_name() if sk else None
    info["sockets"] = {}
    for i in range(mesh.num_sockets()):
        s = mesh.get_socket_by_index(i)
        info["sockets"][str(s.socket_name)] = {
            "bone": str(s.bone_name), "loc": [s.relative_location.x, s.relative_location.y, s.relative_location.z],
            "rot_pyr": [s.relative_rotation.pitch, s.relative_rotation.yaw, s.relative_rotation.roll]}
    info["materials"] = []
    for m in mesh.get_editor_property("materials"):
        mi = m.get_editor_property("material_interface")
        info["materials"].append({"slot": str(m.get_editor_property("material_slot_name")),
                                  "mat": mi.get_path_name() if mi else None})
except Exception as ex:
    info["error"] = repr(ex)

with open(os.path.join(OUT, "SKM_Rifle_info.json"), "w") as f:
    json.dump(info, f, indent=1)
unreal.log("[skm_rifle_export] " + json.dumps(info))
unreal.SystemLibrary.quit_editor()
