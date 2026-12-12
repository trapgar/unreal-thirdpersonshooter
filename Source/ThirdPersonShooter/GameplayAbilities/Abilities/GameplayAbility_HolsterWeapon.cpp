#include "GameplayAbility_HolsterWeapon.h"

#include "AbilitySystemComponent.h"
#include "Abilities/Tasks/AbilityTask_PlayMontageAndWait.h"
#include "Animation/AnimMontage.h"
#include "Equipment/EquipmentManagerComponent.h"
#include "Equipment/QuickBarComponent.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameplayAbility_HolsterWeapon)

UGameplayAbility_HolsterWeapon::UGameplayAbility_HolsterWeapon(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	ActivationPolicy = EModularAbilityActivationPolicy::OnInputTriggered;
	WeaponInstanceType = URangedWeaponItemInstance::StaticClass();
}

bool UGameplayAbility_HolsterWeapon::CanActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayTagContainer* SourceTags, const FGameplayTagContainer* TargetTags, FGameplayTagContainer* OptionalRelevantTags) const
{
	if (!Super::CanActivateAbility(Handle, ActorInfo, SourceTags, TargetTags, OptionalRelevantTags))
	{
		return false;
	}

	if (!FindQuickBar(ActorInfo))
	{
		return false;
	}

	// The equipment list replicates, so this check also holds on the predicting client
	const APawn* Pawn = ActorInfo ? Cast<APawn>(ActorInfo->AvatarActor.Get()) : nullptr;
	UEquipmentManagerComponent* EquipmentManager = Pawn ? Pawn->FindComponentByClass<UEquipmentManagerComponent>() : nullptr;
	return EquipmentManager && WeaponInstanceType && EquipmentManager->GetFirstInstanceOfType(WeaponInstanceType) != nullptr;
}

void UGameplayAbility_HolsterWeapon::ActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilityActivationInfo ActivationInfo, const FGameplayEventData* TriggerEventData)
{
	if (!CommitAbility(Handle, ActorInfo, ActivationInfo))
	{
		EndAbility(Handle, ActorInfo, ActivationInfo, true, true);
		return;
	}

	if (UnequipMontage)
	{
		UAbilityTask_PlayMontageAndWait* MontageTask = UAbilityTask_PlayMontageAndWait::CreatePlayMontageAndWaitProxy(this, NAME_None, UnequipMontage, UnequipMontagePlayRate);
		MontageTask->OnBlendOut.AddDynamic(this, &ThisClass::OnUnequipMontageFinished);
		MontageTask->OnCompleted.AddDynamic(this, &ThisClass::OnUnequipMontageFinished);
		MontageTask->OnInterrupted.AddDynamic(this, &ThisClass::OnUnequipMontageInterrupted);
		MontageTask->OnCancelled.AddDynamic(this, &ThisClass::OnUnequipMontageInterrupted);
		MontageTask->ReadyForActivation();
		return;
	}

	HolsterAndEnd();
}

void UGameplayAbility_HolsterWeapon::OnUnequipMontageFinished()
{
	// Ending the ability ends the montage task, so the weapon is only put away once even though both blend out and completed fire
	HolsterAndEnd();
}

void UGameplayAbility_HolsterWeapon::OnUnequipMontageInterrupted()
{
	// Another montage (e.g. firing or reloading) cut in: keep the weapon out
	EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, true);
}

void UGameplayAbility_HolsterWeapon::HolsterAndEnd()
{
	// HolsterActiveSlot is a server RPC: send it once, from the owning player's machine, like the quickbar listener does for slot changes
	if (CurrentActorInfo && CurrentActorInfo->IsLocallyControlled())
	{
		if (UQuickBarComponent* QuickBar = FindQuickBar(CurrentActorInfo))
		{
			QuickBar->HolsterActiveSlot();
		}
	}

	EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, false);
}

UQuickBarComponent* UGameplayAbility_HolsterWeapon::FindQuickBar(const FGameplayAbilityActorInfo* ActorInfo)
{
	const APawn* Pawn = ActorInfo ? Cast<APawn>(ActorInfo->AvatarActor.Get()) : nullptr;
	const AController* Controller = Pawn ? Pawn->GetController() : nullptr;
	return Controller ? Controller->FindComponentByClass<UQuickBarComponent>() : nullptr;
}
