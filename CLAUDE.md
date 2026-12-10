# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

An Unreal Engine 5.8 third-person shooter. It rebuilds an earlier Lyra-based game without the Lyra template, keeping only the Lyra patterns it understands, and it prefers C++ over Blueprints so changes are diffable. Many classes still mirror their Lyra counterparts (often with a `Modular` prefix instead of `Lyra`), so Lyra's source is a useful reference for intent. The project has one game module, `Source/ThirdPersonShooter`, plus local plugins in `Plugins/` (CommonGame, CommonUser, GameplayMessageRouter, ModularGameplayActors, UIExtension).

## C++ over Blueprints

Prefer C++ to Blueprints. Blueprints are binary LFS assets, so their changes can't be reviewed or diffed in git, while C++ changes can.

- Put new gameplay logic in C++. Expose what designers need to tune or wire up through `UPROPERTY`/`UFUNCTION` (`BlueprintReadOnly`, `BlueprintCallable`, `BlueprintImplementableEvent`) rather than writing the logic in a Blueprint graph.
- Keep Blueprints for what is naturally asset work: data and defaults, asset references, anim graphs and state machines, widget layout, and thin subclasses of C++ classes.
- When a task means changing logic that lives in a Blueprint graph, consider whether it belongs in C++ instead, and say so before rewriting it.

## Building

Engine install: `C:\Program Files\Epic Games\UE_5.8`. Build the editor target from the repo root:

```powershell
& "C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat" ThirdPersonShooterEditor Win64 Development -Project="E:\source\repos\.unreal\ThirdPersonShooter5_8\ThirdPersonShooter.uproject" -WaitMutex
```

- **Header changes need the editor closed.** UBT refuses to build while Live Coding is active, and Live Coding a `UCLASS`/`UPROPERTY`/`UFUNCTION` header change has crashed the editor. Ask the user to save and close the editor first. `.cpp`-only changes can go through Live Coding.
- After a build, relaunch with `UnrealEditor.exe "<repo>\ThirdPersonShooter.uproject"`. Blueprints that call changed C++ need recompiling and saving.
- There are no automated tests or CI workflows. Verify changes in PIE.

## Working with the editor over MCP

`.mcp.json` points at the editor's built-in ModelContextProtocol server (`http://127.0.0.1:8000/mcp`), so it is only reachable while the editor is running. Useful toolsets:

- `editor_toolset.toolsets.blueprint.BlueprintTools`: `list_graphs` then `read_graph_dsl` gives a readable S-expression dump of a Blueprint graph. Use `find_nodes` / `get_node_infos` / `create_node` / `connect_pins` / `delete_node` for edits, then `compile_blueprint`. Graph refs look like `/Game/Path/BP_Name.BP_Name:Graph Name`.
- `editor_toolset.toolsets.asset.AssetTools.save_assets` saves assets; Blueprint edits are not saved automatically.
- `EditorToolset.EditorAppToolset` `StartPIE` / `StopPIE`, and `EditorToolset.LogsToolset.GetLogEntries` for the output log.
- `describe_toolset` output for the large toolsets exceeds the tool-result limit; grep the saved file for `BlueprintTools.<name>` to read one tool's schema.

Loading a Blueprint that hasn't been re-saved since the 5.5 to 5.8 upgrade can mark it dirty. If the user saves on close, it shows up in `git status` with no real edit.

## Assets and Git LFS

`Content/**` and `SourceArt/**/*.{blend,fbx}` are in Git LFS. To see what changed in a binary asset, extract the committed bytes with `git cat-file --filters HEAD:<path>` (plain `git show` returns the LFS pointer) and diff the printable strings of the old and new files (`grep -aoE '[[:print:]]{6,}' file | sort -u`).

`Content/Python/` is exempt from LFS and holds editor Python tooling (`init_unreal.py` runs at editor startup and registers asset validators). Read `Content/Python/README.md` before adding scripts there; those scripts only run inside the editor's interpreter (`py "<script>" args` in the editor console, or `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=...`).

`.ignore` excludes `Content/`, `Intermediate/`, `Saved/` and similar folders from search, so ripgrep-based searches only cover source and config.

## Architecture

### Game features and the game mode

`AThirdPersonShooterGameMode` (`Experiences/`) extends `AModularGameMode`. On `BeginPlay` it loads and activates the Game Feature plugins named in `GameFeaturesToEnable` and runs its own instanced `Actions`. Those actions are the `GameFeatureAction_*` classes in `GameFeatures/`, which add abilities, input context mappings, input bindings, widgets, gameplay cue paths and level instances. Much of the gameplay setup lives in game mode and game feature data assets, not in code.

### Gameplay Ability System

- `UModularAbilitySystemComponent` drives abilities from input tags (`AbilityInputTagPressed/Released`, `ProcessAbilityInput`), Lyra-style.
- Input: `UInputActionToGameplayTagBindings` (data asset) maps Enhanced Input actions to `InputTag.*` gameplay tags. `UGameplayInputComponent` binds them, and `UModularAbilitySet` grants abilities with an `InputTag` attached.
- Abilities derive from `UModularGameplayAbility`. `UGameplayAbility_FromEquipment` and `UGameplayAbility_FromRangedWeapon` give an ability access to the equipment and weapon instance that granted it.
- Native gameplay tags are declared in `ThirdPersonShooterGameplayTags.h/.cpp`; the rest are in `Config/DefaultGameplayTags.ini`.
- Cross-system events use `UGameplayMessageSubsystem` (GameplayMessageRouter plugin) with message structs in `Messages/`.

### Items: inventory, equipment, quickbar

Items use Lyra's definition, instance and fragment pattern, with two parallel layers:

- **Inventory** (`Inventory/`): `UInventoryItemDefinition` holds instanced `UInventoryItemFragment`s (e.g. `InventoryFragment_EquippableItem`, `_SetStats`, `_RefillAmmunition`). `UInventoryManagerComponent` holds `UInventoryItemInstance`s with stat tag stacks (`Common/GameplayTagStack.h`).
- **Equipment** (`Equipment/`): `UEquipmentItemDefinition` names an `InstanceType`, `AbilitySetsToGrant` (granted while equipped, or on pickup if `bIsPassive`) and `UEquipmentItemFragment`s (animation layers, cosmetics, quickbar icon). `UEquipmentManagerComponent` creates `UEquipmentItemInstance`s, which record their source inventory item and the actors they spawned. The weapon actor's root component carries the `Muzzle` socket.
- `UQuickBarComponent` and its subclass `UBeltComponent` are controller components that equip and unequip inventory items by slot.
- Weapons: `URangedWeaponItemInstance` holds fire stats (RPM, spread, recoil, muzzle velocity, projectile class). `UGameplayAbility_RangedWeapon_Fire` spawns `ARangedWeaponProjectile` actors on the crosshair ray, level with the muzzle, falling back to the muzzle when the barrel is obstructed. Projectiles render on that real path from the first frame; a muzzle-to-path visual blend was tried and removed because it looked worse. The muzzle flash cue uses `GetMuzzleLocation()`. The fire flow itself (`EventFire`) is in the `GA_Weapon_Fire` Blueprint, which the per-weapon abilities inherit.

### Other systems

- **Camera** (`Camera/`): Lyra-style camera mode stack (`UDynamicCameraComponent`, `UDynamicCameraMode_ThirdPerson`, penetration-avoidance feelers).
- **Interaction** (`Interaction/`): `IInteractableTarget` options found by ability tasks that scan or trace on `Custom_TraceChannel_Interaction`.
- **Collision**: custom channels are `#define`d in `Physics/CustomCollisionChannels.h` (`Custom_TraceChannel_Projectile` is `ECC_GameTraceChannel2`). They must stay in sync with `Config/DefaultEngine.ini`.
- **UI**: CommonUI with UIExtension points; `GameFeatureAction_AddWidgets` pushes HUD layouts.
- **Vehicles**: Chaos Modular Vehicle based (`Vehicles/`).

## Known issues

See the Backlog section of `README.md`, which lists known bugs (e.g. a shotgun crash traced to `GCNL_Character_Damaged`, an access violation on editor exit). The inventory and equipment lists don't use `FFastArraySerializer`, and it's commented out in `FGameplayTagStackContainer`, so their multiplayer replication is incomplete. Only `PawnCosmeticsComponent` uses it today.
