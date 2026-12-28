// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "GameFramework/Actor.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "Abilities/GameplayAbility.h"
#include "AbilitySystemComponent.h"
#include "AbilitySystemInterface.h"
#include "GameplayAbilities/ModularAbilityAttenuatorInterface.h"
#include "GameplayAbilities/ModularGameplayEffectContext.h"

#include "RangedWeaponProjectile.generated.h"

class UProjectileMovementComponent;
class USphereComponent;
class URangedWeaponItemInstance;
class UNiagaraComponent;
class UNiagaraSystem;

/**
 * ARangedWeaponProjectile
 * 
 * Projectile fire from a ranged weapon.
 */
UCLASS(Abstract, Blueprintable, HideCategories=("Actor Tick", "Component Tick", "Input", "HLOD"))
class THIRDPERSONSHOOTER_API ARangedWeaponProjectile : public AActor
{
	GENERATED_BODY()

public:

	ARangedWeaponProjectile();

public:

	void OnConstruction(const FTransform& Transform) override;

public:

	// The projectile's collision volume.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly)
	TObjectPtr<USphereComponent> CollisionVolume;

	// The projectile's movement component.
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, meta=(DisplayName="Projectile Movement Component"))
	UProjectileMovementComponent* ProjectileMovementComponent;

	// Parent RangedWeaponItemInstance of the projectile
	UPROPERTY(BlueprintReadOnly, meta=(ExposeOnSpawn = true))
	URangedWeaponItemInstance* Weapon;

	// Creates a new effect context for the projectile, where the ranged weapon is the ability source for attenuation.
	UFUNCTION(BlueprintCallable)
	FGameplayEffectContextHandle MakeEffectContext() const;

	// Fraction of the weapon's damage this projectile still deals: 1 until it penetrates something
	UFUNCTION(BlueprintCallable)
	float GetDamageScale() const;

	/** Function called when projectile hits something */
	UFUNCTION()
	void OnHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

	/** Decal to spawn on projectile impact (bullet hole, etc) */
	UPROPERTY(BlueprintReadWrite, EditDefaultsOnly, Category="Default")
	TObjectPtr<UNiagaraComponent> ImpactDecal;

	/** Decal system the impact cue spawns in place of the default bullet hole. Leave empty to use the bullet hole. */
	UPROPERTY(BlueprintReadOnly, EditDefaultsOnly, Category="Default")
	TObjectPtr<UNiagaraSystem> ImpactDecalSystem;

public:

	UFUNCTION(BlueprintImplementableEvent)
	void K2_OnHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

private:
	// Sets the projectile up to carry on past Hit, using up penetration power. Returns false if the hit stops it.
	bool TryPenetrate(const FHitResult& Hit);

	FVector StartingLocation;

	// What is left of the weapon's PenetrationPower
	float RemainingPenetrationPower = 0.0f;

};
