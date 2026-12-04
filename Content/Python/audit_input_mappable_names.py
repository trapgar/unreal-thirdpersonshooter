"""
Audit every player-mappable input binding in the project for duplicate mapping names.

Why this check exists
---------------------
Enhanced Input files every player-mappable binding into the player's key profile
keyed by `UPlayerMappableKeySettings::Name` (see `GetMappingName()`). Two bindings
that share that name collapse into one `FKeyMappingRow`.

`IEnhancedInputSubsystemInterface::RebuildControlMappings` then *replaces* each
mapping's key with every key in its row (`Mapping.Key = PlayerMappedKey`), and the
row filter — `UEnhancedPlayerMappableKeyProfile::DoesMappingPassQueryOptions` with
`bMatchBasicKeyTypes` — only distinguishes gamepad / touch / gesture keys. Every
plain keyboard-or-mouse key in a row therefore cross-matches every other, so a name
collision silently binds one action's key to all the other actions sharing the name.

This was harmless until UE 5.8, which changed
`UEnhancedInputDeveloperSettings::bEnableUserSettings` from `false` to `true`. A
project that never set it in `DefaultInput.ini` inherits the engine default and
switches the whole key-profile system on at upgrade, turning latent duplicate names
into live cross-bindings.

The engine's own `UPlayerMappableKeySettings::IsDataValid` only checks that `Name`
is not `NAME_None` — it does not look for duplicates. Hence this script.

Sharing a name across several *mappings of the same action* is correct and expected
(that is how one action carries a keyboard key plus a gamepad key, or several slots).
Only a name used by more than one distinct `UInputAction` is reported.

Usage
-----
Runs inside the editor's embedded Python, so invoke it from the editor console:

    py "E:/source/repos/.unreal/ThirdPersonShooter5_8/Content/Python/audit_input_mappable_names.py"

Headless, for CI — exits 1 when a collision is found:

    UnrealEditor-Cmd.exe <project>.uproject -run=pythonscript \
        -script="Content/Python/audit_input_mappable_names.py"

Importable too, since Content/Python is on sys.path:

    from audit_input_mappable_names import find_collisions
    for name, actions, sources in find_collisions():
        ...
"""

import argparse
import sys

import unreal

ENHANCED_INPUT_MODULE = "/Script/EnhancedInput"
SETTINGS_PROP = "player_mappable_key_settings"

# FName NAME_None stringifies to "None"; treat it as "no name set".
_EMPTY_NAMES = ("", "None")


def _iter_assets(class_name):
    """Yield every loaded asset of `class_name` from the EnhancedInput module."""
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    class_path = unreal.TopLevelAssetPath(ENHANCED_INPUT_MODULE, class_name)
    for asset_data in registry.get_assets_by_class(class_path, True):
        asset = asset_data.get_asset()
        if asset is not None:
            yield asset


def _settings_of(obj):
    """Return the UPlayerMappableKeySettings on `obj`, or None."""
    if obj is None:
        return None
    try:
        return obj.get_editor_property(SETTINGS_PROP)
    except Exception:
        return None


def _unwrap_mapping_data(data):
    """Return the mapping array inside an FInputMappingContextMappingData."""
    if data is None:
        return []
    try:
        return list(data.get_editor_property("mappings") or [])
    except Exception:
        pass
    try:
        return list(data)
    except TypeError:
        return []


def _mappings_of(context):
    """Return every key mapping an input mapping context defines.

    UE 5.8 moved these out of the flat `Mappings` array into `DefaultKeyMappings`,
    a struct wrapping the array, plus `MappingProfileOverrides` keyed by key-profile
    id (what `GetMappingsForProfile` reads). `Mappings` still exists but comes back
    empty, so asking for the old name alone silently audits nothing. Both shapes are
    handled so this keeps working across engine versions.
    """
    collected = []

    try:
        collected.extend(_unwrap_mapping_data(context.get_editor_property("default_key_mappings")))
    except Exception:
        pass

    try:
        overrides = context.get_editor_property("mapping_profile_overrides")
    except Exception:
        overrides = None
    if overrides:
        try:
            profiles = list(overrides.values())
        except AttributeError:
            profiles = list(overrides)
        for profile in profiles:
            collected.extend(_unwrap_mapping_data(profile))

    if not collected:
        try:
            collected = list(context.get_editor_property("mappings") or [])
        except Exception:
            collected = []

    return collected


def _mapping_name(settings):
    """Return the mapping name held by `settings`, or None if unset."""
    if settings is None:
        return None
    try:
        name = str(settings.get_editor_property("name") or "").strip()
    except Exception:
        return None
    return None if name in _EMPTY_NAMES else name


def _effective_settings(mapping):
    """Resolve a mapping's settings the way FEnhancedActionKeyMapping does.

    Mirrors FEnhancedActionKeyMapping::GetPlayerMappableKeySettings():
    inherit from the action, override with the mapping's own, or ignore entirely.
    """
    action = mapping.get_editor_property("action")
    try:
        behavior = str(mapping.get_editor_property("setting_behavior")).upper()
    except Exception:
        behavior = ""

    if "OVERRIDE" in behavior:
        return action, _settings_of(mapping)
    if "IGNORE" in behavior:
        return action, None
    return action, _settings_of(action)


def _key_label(mapping):
    try:
        return str(mapping.get_editor_property("key").get_editor_property("key_name"))
    except Exception:
        return "?"


def collect_bindings():
    """Map each mapping name to the actions using it.

    Returns {mapping_name: {action_path: [source description, ...]}}.
    """
    names = {}

    def record(name, action, source):
        if not name:
            return
        action_path = action.get_path_name() if action is not None else "<no action>"
        names.setdefault(name, {}).setdefault(action_path, []).append(source)

    # Input actions carry the default settings that mappings inherit.
    for action in _iter_assets("InputAction"):
        record(
            _mapping_name(_settings_of(action)),
            action,
            "%s (action default)" % action.get_name(),
        )

    # Mapping contexts are what actually get registered into the key profile.
    for context in _iter_assets("InputMappingContext"):
        mappings = _mappings_of(context)
        for index, mapping in enumerate(mappings):
            action, settings = _effective_settings(mapping)
            record(
                _mapping_name(settings),
                action,
                "%s mappings[%d] key=%s" % (context.get_name(), index, _key_label(mapping)),
            )

    return names


def find_collisions():
    """Return [(mapping_name, [action_path, ...], {action_path: [source, ...]})].

    A collision is one mapping name claimed by more than one distinct input action.
    """
    collisions = []
    for name, actions in sorted(collect_bindings().items()):
        if len(actions) > 1:
            collisions.append((name, sorted(actions), actions))
    return collisions


def actions_sharing_name_with(action):
    """Return (mapping_name, [other action path, ...]) for a single input action.

    Used by the editor validator in init_unreal.py to check one asset at a time.
    `others` is empty when the action's mapping name is unset or unique.
    """
    name = _mapping_name(_settings_of(action))
    if not name:
        return name, []
    own_path = action.get_path_name()
    others = sorted(
        path for path in collect_bindings().get(name, {}) if path != own_path
    )
    return name, others


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="audit_input_mappable_names",
        description="Report player-mappable key settings names shared by more than one input action.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Print nothing when no collisions are found.",
    )
    args = parser.parse_args(argv)

    collisions = find_collisions()

    if not collisions:
        if not args.quiet:
            unreal.log("[audit_input_mappable_names] no duplicate mapping names found.")
        return 0

    for name, action_paths, sources in collisions:
        unreal.log_error(
            "[audit_input_mappable_names] mapping name '%s' is shared by %d input actions "
            "- Enhanced Input will cross-bind their keys:" % (name, len(action_paths))
        )
        for action_path in action_paths:
            unreal.log_error("    %s" % action_path)
            for source in sources[action_path]:
                unreal.log_error("        via %s" % source)
        unreal.log_error(
            "    fix: give each action a unique PlayerMappableKeySettings > Name."
        )

    unreal.log_error(
        "[audit_input_mappable_names] %d duplicate mapping name(s)." % len(collisions)
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
