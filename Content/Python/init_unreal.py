"""
Editor startup hook. Run automatically by the Python plugin for every mounted
content root's `Python` folder.

Registers the project's asset validators. Validators run on save (when
"Validate on Save" is on in Project Settings > Editor > Data Validation), from
right-click > Asset Actions > Validate Assets in the content browser, and from
the `DataValidation` commandlet in CI.
"""

import unreal

import audit_input_mappable_names as audit


@unreal.uclass()
class InputMappableNameValidator(unreal.EditorValidatorBase):
    """Fails an InputAction whose player-mappable name is used by another action.

    Enhanced Input keys the player's rebinding profile on
    `PlayerMappableKeySettings > Name` and cross-binds the keys of every mapping
    sharing a name, so a duplicate silently steals keys between actions. See the
    module docstring in audit_input_mappable_names.py for the mechanism.
    """

    @unreal.ufunction(override=True)
    def k2_can_validate_asset(self, in_asset):
        return isinstance(in_asset, unreal.InputAction)

    @unreal.ufunction(override=True)
    def k2_validate_loaded_asset(self, in_asset):
        try:
            name, others = audit.actions_sharing_name_with(in_asset)
        except Exception as error:  # never block a save on a bug in here
            self.asset_warning(in_asset, "Could not check mapping name: %s" % error)
            return unreal.DataValidationResult.NOT_VALIDATED

        if others:
            self.asset_fails(
                in_asset,
                "PlayerMappableKeySettings > Name '%s' is also used by: %s. "
                "Enhanced Input will cross-bind their keys - give each action a "
                "unique name." % (name, ", ".join(others)),
            )
            return unreal.DataValidationResult.INVALID

        self.asset_passes(in_asset)
        return unreal.DataValidationResult.VALID


# The subsystem keeps only a raw pointer, so hold a reference here to keep the
# instance from being garbage collected.
_VALIDATORS = []


def register_validators():
    """Instantiate and register this project's validators. Idempotent per session."""
    subsystem = unreal.get_editor_subsystem(unreal.EditorValidatorSubsystem)
    if subsystem is None:
        unreal.log_warning(
            "[init_unreal] EditorValidatorSubsystem unavailable; validators not registered."
        )
        return []

    registered = []
    for validator_class in (InputMappableNameValidator,):
        if any(isinstance(existing, validator_class) for existing in _VALIDATORS):
            continue
        validator = validator_class()
        subsystem.add_validator(validator)
        _VALIDATORS.append(validator)
        registered.append(validator_class.__name__)

    if registered:
        unreal.log("[init_unreal] registered validators: %s" % ", ".join(registered))
    return registered


register_validators()
