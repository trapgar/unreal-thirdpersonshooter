#include "Equipment/Weapons/RangedWeaponProjectileMovementComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(RangedWeaponProjectileMovementComponent)

UProjectileMovementComponent::EHandleBlockingHitResult URangedWeaponProjectileMovementComponent::HandleBlockingHit(const FHitResult& Hit, float TimeTick, const FVector& MoveDelta, float& SubTickTimeRemaining)
{
	if (PendingExitLocation.IsSet() && UpdatedComponent)
	{
		UpdatedComponent->SetWorldLocation(PendingExitLocation.GetValue());
		PendingExitLocation.Reset();

		// Spend the rest of the frame moving on from the exit point
		SubTickTimeRemaining = TimeTick * (1.0f - Hit.Time);
		return EHandleBlockingHitResult::AdvanceNextSubstep;
	}

	return Super::HandleBlockingHit(Hit, TimeTick, MoveDelta, SubTickTimeRemaining);
}
