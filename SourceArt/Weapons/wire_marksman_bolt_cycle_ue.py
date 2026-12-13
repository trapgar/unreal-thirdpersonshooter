"""Give the marksman rifle its bolt cycle: WID_Marksman's animation fragment gets AM_MM_Rifle_Bolt_Cycle as its
CycleActionMontage (open at OPEN_TIME), and AbilitySet_Marksman grants UGameplayAbility_RangedWeapon_CycleAction (no input tag).

Needs the C++ build that adds those types. Runs in a second, offscreen Unreal editor with no other editor open:

    UnrealEditor.exe <uproject> -ExecutePythonScript="<this file>" -RenderOffscreen -unattended -nop4 -nosplash

Safe to re-run: the ability is only added once.
"""
import unreal

WID = "/Game/Items/Weapons/Marksman/WID_Marksman"
ABILITY_SET = "/Game/Items/Weapons/Marksman/AbilitySet_Marksman"
MONTAGE = "/Game/Characters/Heroes/Mannequin/Animations/Actions/AM_MM_Rifle_Bolt_Cycle"
# Bolt fully back (bolt_cycle_anim.py: pulled back by frame 15, held to 18). After the last round the montage plays to
# here, the reload runs, then the montage resumes from here.
OPEN_TIME = 16 / 30.0
QUIT = True

try:
    montage = unreal.load_asset(MONTAGE)

    wid = unreal.load_asset(WID)
    cdo = unreal.get_default_object(wid.generated_class())
    frag = next(f for f in cdo.get_editor_property("fragments")
                if isinstance(f, unreal.EquipmentFragment_AnimationLayers))
    frag.modify()
    frag.set_editor_property("cycle_action_montage", montage)
    frag.set_editor_property("cycle_action_open_time", OPEN_TIME)
    unreal.EditorAssetLibrary.save_asset(WID, only_if_is_dirty=False)

    ability_cls = unreal.GameplayAbility_RangedWeapon_CycleAction.static_class()
    aset = unreal.load_asset(ABILITY_SET)
    grants = list(aset.get_editor_property("granted_gameplay_abilities"))
    if not any(g.get_editor_property("ability") == ability_cls for g in grants):
        # the struct's fields are EditDefaultsOnly, which Python's set_editor_property refuses: import them as text
        g = unreal.ModularAbilitySet_GameplayAbility()
        g.import_text('(Ability="%s",AbilityLevel=1,InputTag=(TagName="None"))' % ability_cls.get_path_name())
        if g.get_editor_property("ability") != ability_cls:
            raise RuntimeError("couldn't fill the ability set entry: %s" % g.export_text())
        grants.append(g)
        aset.modify()
        aset.set_editor_property("granted_gameplay_abilities", grants)
    unreal.EditorAssetLibrary.save_asset(ABILITY_SET, only_if_is_dirty=False)

    # read back from fresh loads
    frag2 = next(f for f in unreal.get_default_object(unreal.load_asset(WID).generated_class()).get_editor_property("fragments")
                 if isinstance(f, unreal.EquipmentFragment_AnimationLayers))
    unreal.log("[bolt_wire] fragment montage=%s open=%.3f | ability set=%s" % (
        frag2.get_editor_property("cycle_action_montage"), frag2.get_editor_property("cycle_action_open_time"),
        [str(g.get_editor_property("ability").get_name()) for g in
         unreal.load_asset(ABILITY_SET).get_editor_property("granted_gameplay_abilities")]))
except Exception as e:
    unreal.log_error("[bolt_wire] failed: %r" % e)
if QUIT:
    unreal.SystemLibrary.quit_editor()
