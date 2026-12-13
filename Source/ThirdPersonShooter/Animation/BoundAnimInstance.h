// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "Animation/AnimInstance.h"
#include "GameplayEffectTypes.h"
#include "BoundAnimInstance.generated.h"

class UAbilitySystemComponent;


/**
 * UBoundAnimInstance
 *
 *	The base game animation instance class used by this project.
 */
UCLASS(Config = Game)
class UBoundAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:

	UBoundAnimInstance(const FObjectInitializer& ObjectInitializer);

	virtual void InitializeWithAbilitySystem(UAbilitySystemComponent* ASC);

	/**
	 * Sets the world-space point the left hand reaches for. It only has an effect while the playing animation
	 * raises the ReachAlphaCurveName curve (e.g. the item-grab montage), so it never needs clearing.
	 */
	UFUNCTION(BlueprintCallable, Category = "Animation|Reach")
	void SetHandReachTarget(FVector WorldLocation);

	/** Sets the hand reach target on the main anim instance of Actor's skeletal mesh, if it is a UBoundAnimInstance. */
	UFUNCTION(BlueprintCallable, Category = "Animation|Reach", meta = (DefaultToSelf = "Actor"))
	static void SetHandReachTargetOnActor(AActor* Actor, FVector WorldLocation);

protected:

#if WITH_EDITOR
	virtual EDataValidationResult IsDataValid(class FDataValidationContext& Context) const override;
#endif // WITH_EDITOR

	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

protected:

	// Gameplay tags that can be mapped to blueprint variables. The variables will automatically update as the tags are added or removed.
	// These should be used instead of manually querying for the gameplay tags.
	UPROPERTY(EditDefaultsOnly, Category = "GameplayTags")
	FGameplayTagBlueprintPropertyMap GameplayTagPropertyMap;

	UPROPERTY(BlueprintReadOnly, Category = "Character State Data")
	float GroundDistance = -1.0f;

	void UpdateHandReach();

	// ---- Left-hand reach. Positions are mesh component space: forward +Y, left +X, up +Z, origin at the feet.

	/** Animation curve that fades the reach in and out (0 = animation as authored, 1 = reach the target). */
	UPROPERTY(EditDefaultsOnly, Category = "Reach")
	FName ReachAlphaCurveName = TEXT("GrabReachAlpha");

	/** Where the animation's grab closes (between the knuckles) at full reach. */
	UPROPERTY(EditDefaultsOnly, Category = "Reach")
	FVector AuthoredReachGraspCS = FVector(26.0, 70.0, 99.0);

	/** Where the animation's left wrist (hand_l) is at full reach. */
	UPROPERTY(EditDefaultsOnly, Category = "Reach")
	FVector AuthoredReachWristCS = FVector(24.5, 61.6, 105.4);

	/** Point the torso turns about (spine_03 in the grab pose). */
	UPROPERTY(EditDefaultsOnly, Category = "Reach")
	FVector ReachPivotCS = FVector(1.5, -1.0, 110.5);

	/** Share of the turn toward the target taken by the spine; the arm IK covers the rest. */
	UPROPERTY(EditDefaultsOnly, Category = "Reach", meta = (ClampMin = "0.0", ClampMax = "1.0"))
	float ReachSpineShare = 0.6f;

	/** Largest spine turn, in degrees. */
	UPROPERTY(EditDefaultsOnly, Category = "Reach", meta = (ClampMin = "0.0", ClampMax = "90.0"))
	float ReachMaxSpineAngle = 40.0f;

	/** 0..1 weight for the reach spine turn and left-arm IK nodes. */
	UPROPERTY(BlueprintReadOnly, Category = "Reach")
	float LeftHandReachAlpha = 0.0f;

	/** Two Bone IK effector for hand_l, component space. */
	UPROPERTY(BlueprintReadOnly, Category = "Reach")
	FVector LeftHandReachEffectorCS = FVector::ZeroVector;

	/** Component-space rotation to add to each of two spine bones (half of the spine turn each). */
	UPROPERTY(BlueprintReadOnly, Category = "Reach")
	FRotator ReachSpineRotationHalf = FRotator::ZeroRotator;

private:

	FVector HandReachTargetWS = FVector::ZeroVector;
	bool bHasHandReachTarget = false;
};
