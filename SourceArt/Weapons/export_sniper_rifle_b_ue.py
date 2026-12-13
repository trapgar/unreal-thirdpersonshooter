"""Export Sniper_Rifle_B to FBX and dump how the marksman rifle attaches to Manny's hand.

Runs in a second, offscreen Unreal editor (headless -run=pythonscript crashes on skeletal-mesh export):

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

Writes SourceArt/Weapons/Sniper_Rifle_B.fbx, SM_Scope_25x56_X.fbx (the marksman scope) and Sniper_Rifle_B_attach.json (weapon_r socket on
SKM_Manny, the equip fragment's attach transform, B_Marksman's component transforms, mesh sockets).
"""
import json, os, unreal

OUT = r"E:/source/repos/.unreal/ThirdPersonShooter5_8/SourceArt/Weapons"
MESH = "/Game/MilitaryWeapDark/Weapons/Sniper_Rifle_B"
QUIT = True


def xf(t):
    l, r, s = t.translation, t.rotation.rotator(), t.scale3d
    return {"loc": [l.x, l.y, l.z], "rot_pyr": [r.pitch, r.yaw, r.roll], "scale": [s.x, s.y, s.z]}


info = {}
try:
    mesh = unreal.load_asset(MESH)
    task = unreal.AssetExportTask()
    opts = unreal.FbxExportOption()
    opts.set_editor_property("export_morph_targets", False)
    opts.set_editor_property("level_of_detail", False)
    opts.set_editor_property("collision", False)
    for k, v in (("object", mesh), ("filename", os.path.join(OUT, "Sniper_Rifle_B.fbx")), ("automated", True),
                 ("replace_identical", True), ("prompt", False), ("options", opts)):
        task.set_editor_property(k, v)
    info["export_ok"] = unreal.Exporter.run_asset_export_task(task)

    info["rifle_sockets"] = {}
    for i in range(mesh.num_sockets()):
        s = mesh.get_socket_by_index(i)
        info["rifle_sockets"][str(s.socket_name)] = {
            "bone": str(s.bone_name), "loc": [s.relative_location.x, s.relative_location.y, s.relative_location.z],
            "rot_pyr": [s.relative_rotation.pitch, s.relative_rotation.yaw, s.relative_rotation.roll]}

    manny = unreal.load_asset("/Game/Characters/Heroes/Mannequin/Meshes/SKM_Manny")
    for name in ("weapon_r", "weapon_l"):
        s = manny.find_socket(name)
        if s:
            info["manny_" + name] = {"bone": str(s.bone_name),
                                     "loc": [s.relative_location.x, s.relative_location.y, s.relative_location.z],
                                     "rot_pyr": [s.relative_rotation.pitch, s.relative_rotation.yaw, s.relative_rotation.roll],
                                     "scale": [s.relative_scale.x, s.relative_scale.y, s.relative_scale.z]}

    # B_Marksman's components (CDO + SCS templates)
    bp = unreal.load_asset("/Game/Items/Weapons/Marksman/B_Marksman")
    comps = []
    try:
        sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
        handles = sub.k2_gather_subobject_data_for_blueprint(bp)
        for h in handles:
            d = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)
            o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(d)
            e = {"name": o.get_name(), "class": o.get_class().get_name()}
            if isinstance(o, unreal.SceneComponent):
                e["loc"] = list(o.get_editor_property("relative_location").to_tuple())
                r = o.get_editor_property("relative_rotation"); e["rot_pyr"] = [r.pitch, r.yaw, r.roll]
                e["scale"] = list(o.get_editor_property("relative_scale3d").to_tuple())
                p = o.get_attach_parent(); e["parent"] = p.get_name() if p else None
                e["socket"] = str(o.get_attach_socket_name())
            if isinstance(o, unreal.SkeletalMeshComponent):
                m = o.get_editor_property("skeletal_mesh_asset"); e["mesh"] = m.get_path_name() if m else None
            if isinstance(o, unreal.StaticMeshComponent):
                m = o.get_editor_property("static_mesh"); e["mesh"] = m.get_path_name() if m else None
            comps.append(e)
    except Exception as ex:
        comps.append({"error": repr(ex)})
    info["b_marksman_components"] = comps

    # the scope child actor (B_Attachment_Scope) and its static mesh
    scope_comps = []
    try:
        handles = sub.k2_gather_subobject_data_for_blueprint(unreal.load_asset("/Game/Items/Weapons/Marksman/B_Attachment_Scope"))
        for h in handles:
            o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
            e = {"name": o.get_name(), "class": o.get_class().get_name()}
            if isinstance(o, unreal.SceneComponent):
                e["loc"] = list(o.get_editor_property("relative_location").to_tuple())
                r = o.get_editor_property("relative_rotation"); e["rot_pyr"] = [r.pitch, r.yaw, r.roll]
                e["scale"] = list(o.get_editor_property("relative_scale3d").to_tuple())
            if isinstance(o, unreal.StaticMeshComponent):
                m = o.get_editor_property("static_mesh"); e["mesh"] = m.get_path_name() if m else None
            scope_comps.append(e)
    except Exception as ex:
        scope_comps.append({"error": repr(ex)})
    info["b_attachment_scope_components"] = scope_comps
    scope = unreal.load_asset("/Game/FPS_Weapon_Bundle/Weapons/Meshes/Accessories/SM_Scope_25x56_X")
    t2 = unreal.AssetExportTask()
    o2 = unreal.FbxExportOption(); o2.set_editor_property("collision", False); o2.set_editor_property("level_of_detail", False)
    for k, v in (("object", scope), ("filename", os.path.join(OUT, "SM_Scope_25x56_X.fbx")), ("automated", True),
                 ("replace_identical", True), ("prompt", False), ("options", o2)):
        t2.set_editor_property(k, v)
    info["scope_export_ok"] = unreal.Exporter.run_asset_export_task(t2)
except Exception as ex:
    info["error"] = repr(ex)

with open(os.path.join(OUT, "Sniper_Rifle_B_attach.json"), "w") as f:
    json.dump(info, f, indent=1)
unreal.log("[sniper_export] " + json.dumps(info))
if QUIT:
    unreal.SystemLibrary.quit_editor()
