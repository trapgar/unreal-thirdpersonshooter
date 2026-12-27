"""Imports the E11 fire sound: four takes as SoundWaves, and the MetaSound that picks between them.

SFX_Weapon_E11Blaster_Fire is a preset of sfx_Random_nl_meta, the patch the rifle shot also uses. Each shot plays a
random take with a random pitch shift.

Runs inside the Unreal editor's Python (an offscreen second editor works:
  UnrealEditor.exe <uproject> -ExecutePythonScript=<this file> -RenderOffscreen -unattended -nop4 -nosplash).
Writes to /Game/Audio/SoundWaves/Weapons, next to the other weapon sounds.
"""
import os

import unreal

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DEST_PATH = "/Game/Audio/SoundWaves/Weapons"
TAKES = ["SFX_Blaster_Fire_C_HeavyBolt" + suffix for suffix in ("", "_02", "_03", "_04")]
WAVE_NAME = "sfx_Weapon_E11Blaster_MainLayer_%02d"
METASOUND_NAME = "SFX_Weapon_E11Blaster_Fire"
PARENT = "/Game/Audio/MetaSounds/sfx_Random_nl_meta"
PITCH_SEMITONES = (-1.0, 1.0)


def import_wave(source_name, asset_name):
    task = unreal.AssetImportTask()
    task.filename = os.path.join(SRC_DIR, source_name + ".wav")
    task.destination_path = DEST_PATH
    task.destination_name = asset_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    wave = unreal.load_asset(f"{DEST_PATH}/{asset_name}")
    assert isinstance(wave, unreal.SoundWave), f"import failed: {asset_name}"
    return wave


def check(result, what):
    assert result == unreal.MetaSoundBuilderResult.SUCCEEDED, f"{what} failed"


def build_metasound(waves):
    builders = unreal.get_engine_subsystem(unreal.MetaSoundBuilderSubsystem)
    editor = unreal.get_editor_subsystem(unreal.MetaSoundEditorSubsystem)
    literals = unreal.MetasoundFrontendLiteralBlueprintAccess
    builder, result = builders.create_source_preset_builder("E11BlasterFire", unreal.load_asset(PARENT))
    check(result, "create preset")
    for name, literal in (("Sounds", literals.create_object_array_meta_sound_literal(waves)),
                          ("Min", literals.create_float_meta_sound_literal(PITCH_SEMITONES[0])),
                          ("Max", literals.create_float_meta_sound_literal(PITCH_SEMITONES[1]))):
        check(builder.set_graph_input_default(name, literal), "set " + name)
    metasound, result = editor.build_to_asset(builder, "", METASOUND_NAME, DEST_PATH)
    check(result, "build asset")
    unreal.EditorAssetLibrary.save_loaded_asset(metasound, only_if_is_dirty=False)
    return metasound


metasound = build_metasound([import_wave(take, WAVE_NAME % i) for i, take in enumerate(TAKES, 1)])
unreal.log(f"[import_blaster_sfx] built {metasound.get_path_name()}")
