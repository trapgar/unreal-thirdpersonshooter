#pragma once

#include "Equipment/EquipmentItemDefinition.h"
#include "Templates/SubclassOf.h"

#include "EquipmentFragment_AnimationLayers.generated.h"

class UEquipmentItemDefinition;
class UObject;

USTRUCT(BlueprintType)
struct FAnimationLayerRule
{
	GENERATED_BODY()

public:

	// Pawn must have all of these tags to apply the animation
	UPROPERTY(EditAnywhere, BlueprintReadOnly, meta = (Categories = "GameplayCue|Cosmetic"))
	FGameplayTagContainer RequiredTags;

	// Animation to play when the tags are met
	UPROPERTY(EditAnywhere, BlueprintReadOnly)
	TSubclassOf<UAnimInstance> Layer;
};


// --------------------------------------------------------

/**
 * UEquipmentFragment_AnimationLayers
 * 
 * Ruleset-based animation layers to apply to the player when the item is equipped
 */
UCLASS(BlueprintType)
class UEquipmentFragment_AnimationLayers : public UEquipmentItemFragment
{
	GENERATED_BODY()

public:

	// Animation Montage to play when item is equipped
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	UAnimMontage* EquipMontage;

	// Animation Montage to play when item is unequipped
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	UAnimMontage* UnequipMontage;

	// Animation Montage to play when item is used to melee
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	UAnimMontage* MeleeMontage;

	// Animation Montage to play when item fails to activate (e.g. on cooldown, or not enough ammo)
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	UAnimMontage* AbilityFailedMontage;

	// Animation Montage to play after each shot that leaves a round in the magazine, e.g. working a bolt-action's bolt.
	// Played by UGameplayAbility_RangedWeapon_CycleAction, which blocks firing until it finishes.
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	TObjectPtr<UAnimMontage> CycleActionMontage;

	// Seconds into CycleActionMontage at which the action is open (e.g. the bolt is back). After the last round the
	// montage plays to here, the reload plays, then the montage resumes from here to close the action.
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation", meta=(ClampMin="0.0", Units="s"))
	float CycleActionOpenTime = 0.0f;

	// List of animation layers to apply to the pawn on equip
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	TArray<FAnimationLayerRule> LayerRules;

	// Animation to play when none of the rules match
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Animation")
	TSubclassOf<UAnimInstance> DefaultLayer;

	// Attempts to pick the best animation layer based on the applied tags
	UFUNCTION(BlueprintCallable, BlueprintPure=false, Category="Animation")
	TSubclassOf<UAnimInstance> PickBestAnimationLayer(const FGameplayTagContainer& AppliedTags) const;

#if WITH_EDITOR
	virtual EDataValidationResult IsDataValid(class FDataValidationContext& Context) const override;
#endif
};
