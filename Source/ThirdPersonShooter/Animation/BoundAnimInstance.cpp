// Copyright Epic Games, Inc. All Rights Reserved.

#include "BoundAnimInstance.h"
#include "AbilitySystemGlobals.h"
#include "Character/ThirdPersonShooterCharacter.h"
#include "Character/ThirdPersonShooterCharacterMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"

#if WITH_EDITOR
#include "Misc/DataValidation.h"
#endif

#include UE_INLINE_GENERATED_CPP_BY_NAME(BoundAnimInstance)


UBoundAnimInstance::UBoundAnimInstance(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void UBoundAnimInstance::InitializeWithAbilitySystem(UAbilitySystemComponent* ASC)
{
	check(ASC);

	GameplayTagPropertyMap.Initialize(this, ASC);
}

#if WITH_EDITOR
EDataValidationResult UBoundAnimInstance::IsDataValid(FDataValidationContext& Context) const
{
	Super::IsDataValid(Context);

	GameplayTagPropertyMap.IsDataValid(this, Context);

	return ((Context.GetNumErrors() > 0) ? EDataValidationResult::Invalid : EDataValidationResult::Valid);
}
#endif // WITH_EDITOR

void UBoundAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();

	if (AActor* OwningActor = GetOwningActor())
	{
		if (UAbilitySystemComponent* ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(OwningActor))
		{
			InitializeWithAbilitySystem(ASC);
		}
	}
}

void UBoundAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);

	if (const AThirdPersonShooterCharacter* Character = Cast<AThirdPersonShooterCharacter>(GetOwningActor()))
	{
		if (UCharacterMovementComponent* CharMoveComp = Character->GetCharacterMovement())
		{
			if (UThirdPersonShooterCharacterMovementComponent* CharMoveCompWithGroundInfo = Cast<UThirdPersonShooterCharacterMovementComponent>(CharMoveComp))
			{
				const FModularCharacterGroundInfo& GroundInfo = CharMoveCompWithGroundInfo->GetGroundInfo();
				GroundDistance = GroundInfo.GroundDistance;
			}
		}
	}

	UpdateHandReach();
}

void UBoundAnimInstance::SetHandReachTarget(FVector WorldLocation)
{
	HandReachTargetWS = WorldLocation;
	bHasHandReachTarget = true;
}

void UBoundAnimInstance::SetHandReachTargetOnActor(AActor* Actor, FVector WorldLocation)
{
	const ACharacter* Character = Cast<ACharacter>(Actor);
	const USkeletalMeshComponent* Mesh = Character ? Character->GetMesh() : (Actor ? Actor->FindComponentByClass<USkeletalMeshComponent>() : nullptr);
	if (UBoundAnimInstance* AnimInstance = Mesh ? Cast<UBoundAnimInstance>(Mesh->GetAnimInstance()) : nullptr)
	{
		AnimInstance->SetHandReachTarget(WorldLocation);
	}
}

void UBoundAnimInstance::UpdateHandReach()
{
	// Curve values are from the last evaluated pose, which is fine for a weight that fades over several frames.
	const float CurveAlpha = bHasHandReachTarget ? GetCurveValue(ReachAlphaCurveName) : 0.0f;
	LeftHandReachAlpha = FMath::Clamp(CurveAlpha, 0.0f, 1.0f);

	const USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	if (LeftHandReachAlpha <= 0.0f || !Mesh)
	{
		LeftHandReachAlpha = 0.0f;
		return;
	}

	const FVector TargetCS = Mesh->GetComponentTransform().InverseTransformPosition(HandReachTargetWS);

	// The turn that would carry the authored grasp point onto the target, seen from the torso.
	const FVector AuthoredDir = (AuthoredReachGraspCS - ReachPivotCS).GetSafeNormal();
	const FVector TargetDir = (TargetCS - ReachPivotCS).GetSafeNormal();
	const FQuat FullTurn = (AuthoredDir.IsNearlyZero() || TargetDir.IsNearlyZero())
		? FQuat::Identity
		: FQuat::FindBetweenNormals(AuthoredDir, TargetDir);

	// The spine takes part of it (clamped); the arm IK reaches the rest of the way.
	const float FullAngle = FullTurn.GetAngle();
	const float SpineAngle = FMath::Min(FullAngle * ReachSpineShare, FMath::DegreesToRadians(ReachMaxSpineAngle));
	const FQuat SpineTurn = (FullAngle > UE_KINDA_SMALL_NUMBER)
		? FQuat::Slerp(FQuat::Identity, FullTurn, SpineAngle / FullAngle)
		: FQuat::Identity;
	ReachSpineRotationHalf = FQuat::Slerp(FQuat::Identity, SpineTurn, 0.5f).Rotator();

	// Put the wrist where it sits relative to the grasp in the animation, turned to face the target.
	LeftHandReachEffectorCS = TargetCS + FullTurn.RotateVector(AuthoredReachWristCS - AuthoredReachGraspCS);
}

