#pragma once

#include "GameplayAbilities/Abilities/ModularGameplayAbility.h"

#include "GameplayAbility_HolsterWeapon.generated.h"

class UAnimMontage;
class UEquipmentItemInstance;
class UQuickBarComponent;

/**
 * UGameplayAbility_HolsterWeapon
 *
 * Plays UnequipMontage, then puts away the weapon in the active quickbar slot and leaves no slot active, so the HUD
 * clears as it is before anything is equipped. The weapon stays in its slot, so selecting or cycling to it draws it again.
 * Unequipping the weapon puts the character back on its unarmed animation layers.
 *
 * Granted from an ability set with an input tag (InputTag.Weapon.Holster), like reload. The hold duration is set on the
 * input action's Hold trigger, not here: the ability activates as soon as the input triggers.
 *
 * It can only activate while the pawn has an equipped item of WeaponInstanceType.
 */
UCLASS()
class THIRDPERSONSHOOTER_API UGameplayAbility_HolsterWeapon : public UModularGameplayAbility
{
	GENERATED_BODY()

public:
	UGameplayAbility_HolsterWeapon(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	virtual bool CanActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayTagContainer* SourceTags = nullptr, const FGameplayTagContainer* TargetTags = nullptr, OUT FGameplayTagContainer* OptionalRelevantTags = nullptr) const override;

	virtual void ActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilityActivationInfo ActivationInfo, const FGameplayEventData* TriggerEventData) override;

protected:
	// The equipment instance type that counts as a weapon. Holstering is refused unless one is equipped.
	UPROPERTY(EditDefaultsOnly, Category="Holster")
	TSubclassOf<UEquipmentItemInstance> WeaponInstanceType;

	// Played before the weapon is unequipped. The weapon is put away once it starts blending out. Without one, the weapon is put away at once.
	UPROPERTY(EditDefaultsOnly, Category="Holster")
	TObjectPtr<UAnimMontage> UnequipMontage;

	UPROPERTY(EditDefaultsOnly, Category="Holster")
	float UnequipMontagePlayRate = 1.0f;

private:
	UFUNCTION()
	void OnUnequipMontageFinished();

	UFUNCTION()
	void OnUnequipMontageInterrupted();

	void HolsterAndEnd();

	static UQuickBarComponent* FindQuickBar(const FGameplayAbilityActorInfo* ActorInfo);
};
