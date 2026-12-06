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
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

public:

	// Over this distance, the projectile's visible parts slide from the weapon's Muzzle socket onto the real
	// flight path. Collision always flies the real path; only components attached directly to the collision
	// volume are offset. 0 disables the blend.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Visual", meta=(ClampMin=0, Units="cm"))
	float MuzzleVisualBlendDistance = 1500.0f;

	// The projectile's collision volume.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly)
	TObjectPtr<USphereComponent> CollisionVolume;

	// The projectile's movement component.
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, meta=(DisplayName="Projectile Movement Component"))
	UProjectileMovementComponent* ProjectileMovementComponent;

	UPROPERTY(BlueprintReadOnly, meta=(ExposeOnSpawn = true))
	URangedWeaponItemInstance* Weapon;

	// Creates a new effect context for the projectile, where the ranged weapon is the ability source for attenuation.
	UFUNCTION(BlueprintCallable)
	FGameplayEffectContextHandle MakeEffectContext() const;

	/** Function called when projectile hits something */
	UFUNCTION()
	void OnHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

	/** Please add a variable description */
	UPROPERTY(BlueprintReadWrite, EditDefaultsOnly, Category="Default")
	TObjectPtr<UNiagaraComponent> ImpactDecal;

	/** Please add a variable description */
	UPROPERTY(BlueprintReadWrite, EditDefaultsOnly, Category="Default")
	TObjectPtr<UNiagaraComponent> ImpactSystem;

public:

	UFUNCTION(BlueprintImplementableEvent)
	void K2_OnHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

private:
	// Finds the weapon's Muzzle socket in world space. False if the weapon actor or socket isn't available.
	bool FindMuzzleLocation(FVector& OutLocation) const;

	// Offsets the visual components by the muzzle offset scaled by Alpha (1 = at the muzzle, 0 = on the real path).
	void ApplyMuzzleVisualOffset(float Alpha);

	FVector StartingLocation;

	// World-space offset from the spawn point to the muzzle, captured at BeginPlay.
	FVector MuzzleVisualOffset = FVector::ZeroVector;

	// Components attached to the collision volume, and their relative locations before any offset.
	TArray<TWeakObjectPtr<USceneComponent>> VisualComponents;
	TArray<FVector> VisualComponentBaseLocations;

	bool bBlendingMuzzleVisuals = false;
	bool bTickEnabledBeforeBlend = false;

};
