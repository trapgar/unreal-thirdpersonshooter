#pragma once

#include "GameFramework/ProjectileMovementComponent.h"

#include "RangedWeaponProjectileMovementComponent.generated.h"

/**
 * URangedWeaponProjectileMovementComponent
 *
 * Projectile movement that can carry on after a blocking hit. The base class always stops or bounces.
 */
UCLASS()
class THIRDPERSONSHOOTER_API URangedWeaponProjectileMovementComponent : public UProjectileMovementComponent
{
	GENERATED_BODY()

public:
	// Call while handling a hit to continue from ExitLocation at the current velocity instead of stopping.
	void PassThroughHit(const FVector& ExitLocation) { PendingExitLocation = ExitLocation; }

protected:
	virtual EHandleBlockingHitResult HandleBlockingHit(const FHitResult& Hit, float TimeTick, const FVector& MoveDelta, float& SubTickTimeRemaining) override;

private:
	TOptional<FVector> PendingExitLocation;
};
