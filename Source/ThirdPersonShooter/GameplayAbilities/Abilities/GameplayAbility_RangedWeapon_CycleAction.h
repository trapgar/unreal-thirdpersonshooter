#pragma once

#include "GameplayAbility_FromRangedWeapon.h"

#include "GameplayAbility_RangedWeapon_CycleAction.generated.h"

class UAbilityTask_WaitDelay;
class UAnimMontage;
class UEquipmentFragment_AnimationLayers;

/**
 * UGameplayAbility_RangedWeapon_CycleAction
 *
 * Works a manual action (e.g. a bolt-action's bolt) after each shot. Triggered by GameplayEvent.Weapon.Fired, which
 * UGameplayAbility_RangedWeapon_Fire sends after every shot with the rounds left in EventMagnitude. Needs the weapon's
 * EquipmentFragment_AnimationLayers to have a CycleActionMontage. A shot fired in ADS doesn't end ADS: the
 * ability waits for the player to leave it. Then it waits StartDelay (so the shot's recoil reads first), and:
 *  - with rounds left, plays the whole montage;
 *  - after the last round, plays the montage up to CycleActionOpenTime (action open), starts the reload, and when the
 *    reload montage blends out resumes the montage from CycleActionOpenTime to close the action. If the reload can't
 *    start (no spare ammo) the montage just carries on and closes. Reloads are blocked until the action is open, so
 *    the auto-reload can't cut in early.
 *
 * While active, including while it waits for ADS to end, it owns Ability.Weapon.NoFiring, which blocks the fire
 * abilities (like reloading does). If something else (a melee, a manual reload) cuts the montage off, it plays again
 * once that is done, so the weapon can't fire until the action has been worked. Scoped ADS
 * (Ability.Type.Action.ADS.Scoped) can't start again from the moment the player leaves ADS until the ability ends.
 *
 * Until the action has been worked, the inventory item carries Equipment.Weapon.NeedsCycling. Swapping weapons ends the
 * ability, but the item keeps the tag, so equipping the weapon again resumes the cycle once the equip montage is done.
 *
 * Grant it from the weapon's ability set with no input tag. Weapons without a CycleActionMontage are unaffected.
 */
UCLASS()
class THIRDPERSONSHOOTER_API UGameplayAbility_RangedWeapon_CycleAction : public UGameplayAbility_FromRangedWeapon
{
	GENERATED_BODY()

public:
	UGameplayAbility_RangedWeapon_CycleAction(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	// Don't activate at all (and so don't block firing) for weapons without a cycle montage
	virtual bool ShouldAbilityRespondToEvent(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayEventData* Payload) const override;

	// Resumes the cycle if the weapon was put away before its action was worked
	virtual void OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) override;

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

	// Abilities held off from when the player leaves ADS until the action is closed
	UPROPERTY(EditDefaultsOnly, Category="Weapon|Action")
	FGameplayTagContainer ScopedADSAbilityTags;

private:
	enum class EPhase : uint8 { Idle, Cycling, Opening, Reloading, Closing };

	UFUNCTION()
	void OnADSEnded();

	UFUNCTION()
	void OnStartDelayFinished();

	// Plays the cycle montage again after an interruption, once nothing else is using the upper body
	UFUNCTION()
	void OnRetryCycle();

	UFUNCTION()
	void OnOpened();

	UFUNCTION()
	void OnMontageFinished();

	UFUNCTION()
	void OnMontageInterrupted();

	UFUNCTION()
	void OnMontageFailedToPlay();

	UFUNCTION()
	void OnReloadWaitTimedOut();

	UFUNCTION()
	void OnAnyMontageStarted(UAnimMontage* Montage);

	UFUNCTION()
	void OnAnyMontageBlendingOut(UAnimMontage* Montage, bool bInterrupted);

	void StartCycle();

	// Ends the ability and lets the weapon fire again. Anything else that ends it (a weapon swap) leaves the action unworked.
	void FinishCycle(bool bWasCancelled);

	void SetNeedsCycling(bool bNeedsCycling);
	void RetryCycleLater();
	bool IsReloading() const;
	bool IsOtherMontagePlaying() const;
	void PlayCycleMontage(float StartTimeSeconds);
	void SetReloadsBlocked(bool bBlocked);
	void SetScopedADSBlocked(bool bBlocked);
	void SetAbilitiesBlocked(const FGameplayTagContainer& Tags, bool bBlocked, bool& bCurrentlyBlocked);
	void UnbindMontageEvents(const FGameplayAbilityActorInfo* ActorInfo);
	const UEquipmentFragment_AnimationLayers* FindAnimationFragment() const;

	EPhase Phase = EPhase::Idle;
	bool bReloadsBlocked = false;
	bool bScopedADSBlocked = false;

	// Picking up a cycle that a weapon swap cut short, rather than following a shot
	bool bResumed = false;

	// Counts down to CycleActionOpenTime while Opening
	UPROPERTY()
	TObjectPtr<UAbilityTask_WaitDelay> OpenTask;

	// The montage that cut in on the open action (the reload); the action closes when it blends out
	TWeakObjectPtr<UAnimMontage> ReloadMontage;
};
