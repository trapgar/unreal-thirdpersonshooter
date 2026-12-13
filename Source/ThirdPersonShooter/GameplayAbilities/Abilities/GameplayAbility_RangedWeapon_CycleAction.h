#pragma once

#include "GameplayAbility_FromRangedWeapon.h"

#include "GameplayAbility_RangedWeapon_CycleAction.generated.h"

class UAnimMontage;
class UEquipmentFragment_AnimationLayers;

/**
 * UGameplayAbility_RangedWeapon_CycleAction
 *
 * Works a manual action (e.g. a bolt-action's bolt) after each shot. Triggered by GameplayEvent.Weapon.Fired, which
 * UGameplayAbility_RangedWeapon_Fire sends after every shot with the rounds left in EventMagnitude. Needs the weapon's
 * EquipmentFragment_AnimationLayers to have a CycleActionMontage. It waits StartDelay (so the shot's recoil reads
 * first), then:
 *  - with rounds left, plays the whole montage;
 *  - after the last round, plays the montage up to CycleActionOpenTime (action open), starts the reload, and when the
 *    reload montage blends out resumes the montage from CycleActionOpenTime to close the action. If the reload can't
 *    start (no spare ammo) the montage just carries on and closes. Reloads are blocked until the action is open, so
 *    the auto-reload can't cut in early.
 *
 * While active it owns Ability.Weapon.NoFiring, which blocks the fire abilities (like reloading does), and it cancels
 * scoped ADS (Ability.Type.Action.ADS.Scoped) and blocks it from reactivating.
 *
 * Grant it from the weapon's ability set with no input tag. Weapons without a CycleActionMontage are unaffected.
 */
UCLASS()
class THIRDPERSONSHOOTER_API UGameplayAbility_RangedWeapon_CycleAction : public UGameplayAbility_FromRangedWeapon
{
	GENERATED_BODY()

public:
	UGameplayAbility_RangedWeapon_CycleAction(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	// Don't activate at all (and so don't cancel scoped ADS) for weapons without a cycle montage
	virtual bool ShouldAbilityRespondToEvent(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayEventData* Payload) const override;

	virtual void ActivateAbility(const FGameplayAbilitySpecHandle Handle,
		const FGameplayAbilityActorInfo* ActorInfo,
		const FGameplayAbilityActivationInfo ActivationInfo,
		const FGameplayEventData* TriggerEventData
	) override;

	virtual void EndAbility(const FGameplayAbilitySpecHandle Handle,
		const FGameplayAbilityActorInfo* ActorInfo,
		const FGameplayAbilityActivationInfo ActivationInfo,
		bool bReplicateEndAbility,
		bool bWasCancelled
	) override;

protected:
	// Seconds after the shot before the montage starts
	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action")
	float StartDelay = 0.15f;

	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action")
	float MontagePlayRate = 1.0f;

	// Gameplay event that starts the reload (what GA_Weapon_AutoReload sends)
	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action")
	FGameplayTag ReloadEventTag;

	// Abilities held off until the action is open after the last round
	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action")
	FGameplayTagContainer ReloadAbilityTags;

	// Safety net: if the action has been left open this long waiting on a reload that never shows up or never blends
	// out, end the ability so firing isn't blocked for good
	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action", meta=(Units="s"))
	float MaxReloadWait = 8.0f;

private:
	enum class EPhase : uint8 { Idle, Cycling, Opening, Reloading, Closing };

	UFUNCTION()
	void OnStartDelayFinished();

	UFUNCTION()
	void OnOpened();

	UFUNCTION()
	void OnMontageFinished();

	UFUNCTION()
	void OnMontageInterrupted();

	UFUNCTION()
	void OnReloadWaitTimedOut();

	UFUNCTION()
	void OnAnyMontageStarted(UAnimMontage* Montage);

	UFUNCTION()
	void OnAnyMontageBlendingOut(UAnimMontage* Montage, bool bInterrupted);

	void PlayCycleMontage(float StartTimeSeconds);
	void SetReloadsBlocked(bool bBlocked);
	void UnbindMontageEvents(const FGameplayAbilityActorInfo* ActorInfo);
	const UEquipmentFragment_AnimationLayers* FindAnimationFragment() const;

	EPhase Phase = EPhase::Idle;
	bool bReloadsBlocked = false;

	// The montage that cut in on the open action (the reload); the action closes when it blends out
	TWeakObjectPtr<UAnimMontage> ReloadMontage;
};
