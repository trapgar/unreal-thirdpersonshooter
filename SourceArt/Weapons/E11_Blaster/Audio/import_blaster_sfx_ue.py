"""Imports the chosen blaster fire sound into the project as a SoundWave.

Runs inside the Unreal editor's Python (an offscreen second editor works:
  UnrealEditor.exe <uproject> -ExecutePythonScript=<this file> -RenderOffscreen -unattended -nop4 -nosplash).
Writes /Game/Audio/SoundWaves/Weapons/SFX_Weapon_E11Blaster_Fire next to the other weapon sounds.
"""
import os

import unreal

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SFX_Blaster_Fire_C_HeavyBolt.wav")
DEST_PATH = "/Game/Audio/SoundWaves/Weapons"
DEST_NAME = "SFX_Weapon_E11Blaster_Fire"

task = unreal.AssetImportTask()
task.filename = SRC
task.destination_path = DEST_PATH
task.destination_name = DEST_NAME
task.automated = True
task.replace_existing = True
task.save = True
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

asset = unreal.load_asset(f"{DEST_PATH}/{DEST_NAME}")
unreal.log(f"[import_blaster_sfx] imported: {task.imported_object_paths} -> {asset} "
           f"({asset.get_class().get_name() if asset else 'FAILED'}, "
           f"{asset.get_editor_property('duration') if asset else 0:.3f} s)")
