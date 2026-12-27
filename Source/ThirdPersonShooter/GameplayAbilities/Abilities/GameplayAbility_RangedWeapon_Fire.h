#pragma once

#include "CoreMinimal.h"
#include "GameplayAbility_FromRangedWeapon.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"

#include "GameplayAbility_RangedWeapon_Fire.generated.h"

THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Gameplay_Message_Weapon_Fired);

/**
 * UAbility_RangedWeapon_Fire
 * 
 * Gameplay ability that handles ranged weapon firing with spread, aiming, etc.
 */
UCLASS()
class THIRDPERSONSHOOTER_API UGameplayAbility_RangedWeapon_Fire : public UGameplayAbility_FromRangedWeapon
{
	GENERATED_BODY()

public:
	// Override OnGiveAbility to set some variables we'll use on fire
	virtual void OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) override;

	// Clean up timers etc on remove
	virtual void OnRemoveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec) override;

	// Fails with Ability.ActivateFail.FireRate until the weapon's fire interval (RoundsPerMinute) has passed
	virtual bool CanActivateAbility(const FGameplayAbilitySpecHandle Handle,
		const FGameplayAbilityActorInfo* ActorInfo,
		const FGameplayTagContainer* SourceTags = nullptr,
		const FGameplayTagContainer* TargetTags = nullptr,
		OUT FGameplayTagContainer* OptionalRelevantTags = nullptr
	) const override;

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

	// Returns the pre-spread projectile spawn transform. Normally this is on the crosshair ray, level with the
	// muzzle and pointing along the ray, so shots land under the crosshair at any distance. If something sits
	// between the barrel and that ray (hugging a wall or corner), it falls back to the muzzle, aimed at whatever
	// the crosshair ray hits, so the shot can't pass through the obstruction. Radius and MaxTraceDistanceInCm
	// only apply to that fallback's aim trace.
	UFUNCTION(BlueprintCallable, Category="Weapon|Accuracy")
	virtual FTransform GetBaseProjectileSpawnTransform(float Radius, float MaxTraceDistanceInCm = 10000.0f) const;

	// World location of the weapon's Muzzle socket, for muzzle flash and other fire effects.
	UFUNCTION(BlueprintPure, Category="Weapon|Accuracy")
	FVector GetMuzzleLocation() const;

	// Returns a spread rotator that is based on the current spread angle & multipliers
	UFUNCTION(BlueprintCallable, Category="Weapon|Accuracy")
	virtual FRotator GetProjectileSpreadRotator() const;

	// Returns a recoil rotator that is based on the current recoil angle multiplier
	UFUNCTION(BlueprintCallable, Category="Weapon|Accuracy")
	virtual FRotator GetWeaponRecoilRotator() const;

protected:
	// Trying to fire before the action has been worked isn't reported: the dry fire montage it triggers would cut off
	// the cycle montage
	virtual void OnAbilityFailedToActivate_Broadcast(const FGameplayTagContainer& FailedReason) const override;

private:
	
	// Weapon root scene component, used to get the muzzle transform on fire
	USceneComponent* WeaponComponent;
};
