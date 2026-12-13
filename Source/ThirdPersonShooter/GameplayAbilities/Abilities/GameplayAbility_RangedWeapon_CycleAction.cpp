#include "GameplayAbility_RangedWeapon_CycleAction.h"

#include "AbilitySystemComponent.h"
#include "Abilities/Tasks/AbilityTask_PlayMontageAndWait.h"
#include "Abilities/Tasks/AbilityTask_WaitDelay.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Equipment/EquipmentItemInstance.h"
#include "Equipment/Fragments/EquipmentFragment_AnimationLayers.h"
#include "NativeGameplayTags.h"
#include "ThirdPersonShooterGameplayTags.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameplayAbility_RangedWeapon_CycleAction)

UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_CycleAction, "Ability.Type.Action.CycleAction");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_Reload, "Ability.Type.Action.Reload");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Weapon_NoFiring, "Ability.Weapon.NoFiring");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_ADS_Scoped, "Ability.Type.Action.ADS.Scoped");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_InputTag_Weapon_Reload, "InputTag.Weapon.Reload");

UGameplayAbility_RangedWeapon_CycleAction::UGameplayAbility_RangedWeapon_CycleAction(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	// No input tag: the fire event is the only way in
	ActivationPolicy = EModularAbilityActivationPolicy::OnInputTriggered;

	FAbilityTriggerData Trigger;
	Trigger.TriggerTag = ThirdPersonShooterGameplayTags::GameplayEvent_Weapon_Fired;
	Trigger.TriggerSource = EGameplayAbilityTriggerSource::GameplayEvent;
	AbilityTriggers.Add(Trigger);

	SetAssetTags(FGameplayTagContainer(TAG_Ability_Type_Action_CycleAction));
	ActivationOwnedTags.AddTag(TAG_Ability_Weapon_NoFiring);
	CancelAbilitiesWithTag.AddTag(TAG_Ability_Type_Action_ADS_Scoped);
	BlockAbilitiesWithTag.AddTag(TAG_Ability_Type_Action_ADS_Scoped);

	ReloadEventTag = TAG_InputTag_Weapon_Reload;
	ReloadAbilityTags.AddTag(TAG_Ability_Type_Action_Reload);
}

bool UGameplayAbility_RangedWeapon_CycleAction::ShouldAbilityRespondToEvent(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayEventData* Payload) const
{
	if (!Super::ShouldAbilityRespondToEvent(ActorInfo, Payload))
	{
		return false;
	}

	const UEquipmentFragment_AnimationLayers* Fragment = FindAnimationFragment();
	return Fragment && Fragment->CycleActionMontage;
}

void UGameplayAbility_RangedWeapon_CycleAction::ActivateAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo,
	const FGameplayEventData* TriggerEventData
)
{
	const UEquipmentFragment_AnimationLayers* Fragment = FindAnimationFragment();
	if (!Fragment || !Fragment->CycleActionMontage || !CommitAbility(Handle, ActorInfo, ActivationInfo))
	{
		EndAbility(Handle, ActorInfo, ActivationInfo, true, true);
		return;
	}

	// The last round: open the action, reload, then close it. Hold the reload off until the action is open.
	const bool bLastRound = TriggerEventData && TriggerEventData->EventMagnitude <= 0.0f;
	if (bLastRound && Fragment->CycleActionOpenTime > 0.0f)
	{
		Phase = EPhase::Opening;
		SetReloadsBlocked(true);
	}
	else
	{
		Phase = EPhase::Cycling;
	}

	if (StartDelay > 0.0f)
	{
		UAbilityTask_WaitDelay* DelayTask = UAbilityTask_WaitDelay::WaitDelay(this, StartDelay);
		DelayTask->OnFinish.AddDynamic(this, &ThisClass::OnStartDelayFinished);
		DelayTask->ReadyForActivation();
		return;
	}

	OnStartDelayFinished();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnStartDelayFinished()
{
	PlayCycleMontage(0.0f);

	if (Phase == EPhase::Opening)
	{
		const float Rate = FMath::Max(MontagePlayRate, UE_KINDA_SMALL_NUMBER);
		UAbilityTask_WaitDelay* OpenTask = UAbilityTask_WaitDelay::WaitDelay(this, FindAnimationFragment()->CycleActionOpenTime / Rate);
		OpenTask->OnFinish.AddDynamic(this, &ThisClass::OnOpened);
		OpenTask->ReadyForActivation();
	}
}

void UGameplayAbility_RangedWeapon_CycleAction::OnOpened()
{
	if (Phase != EPhase::Opening)
	{
		return;
	}

	// Set before the event: a reload that starts interrupts the cycle montage synchronously
	Phase = EPhase::Reloading;
	SetReloadsBlocked(false);

	if (UAnimInstance* AnimInstance = CurrentActorInfo ? CurrentActorInfo->GetAnimInstance() : nullptr)
	{
		AnimInstance->OnMontageStarted.AddUniqueDynamic(this, &ThisClass::OnAnyMontageStarted);
		AnimInstance->OnMontageBlendingOut.AddUniqueDynamic(this, &ThisClass::OnAnyMontageBlendingOut);
	}

	// Locally predicted reloads only start on the controlling machine. On the server, the reload arrives later with
	// the client's activation of it; the montage watch above stays armed for that.
	if (UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo())
	{
		FGameplayEventData Payload;
		Payload.EventTag = ReloadEventTag;
		Payload.Instigator = GetAvatarActorFromActorInfo();
		ASC->HandleGameplayEvent(ReloadEventTag, &Payload);
	}
	// If no reload cuts in (no spare ammo), the montage keeps playing and closes the action itself:
	// OnMontageFinished ends the ability as usual.

	if (MaxReloadWait > 0.0f)
	{
		UAbilityTask_WaitDelay* TimeoutTask = UAbilityTask_WaitDelay::WaitDelay(this, MaxReloadWait);
		TimeoutTask->OnFinish.AddDynamic(this, &ThisClass::OnReloadWaitTimedOut);
		TimeoutTask->ReadyForActivation();
	}
}

void UGameplayAbility_RangedWeapon_CycleAction::OnReloadWaitTimedOut()
{
	if (Phase == EPhase::Reloading)
	{
		EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, true);
	}
}

void UGameplayAbility_RangedWeapon_CycleAction::OnAnyMontageStarted(UAnimMontage* Montage)
{
	const UEquipmentFragment_AnimationLayers* Fragment = FindAnimationFragment();
	const UAnimMontage* CycleMontage = Fragment ? Fragment->CycleActionMontage.Get() : nullptr;
	if (Phase != EPhase::Reloading || ReloadMontage.IsValid() || !Montage || !CycleMontage || Montage == CycleMontage
		|| Montage->GetGroupName() != CycleMontage->GetGroupName())
	{
		return;
	}

	// Something took over the cycle montage's slot group (the reload): close the action once it blends out
	ReloadMontage = Montage;
}

void UGameplayAbility_RangedWeapon_CycleAction::OnAnyMontageBlendingOut(UAnimMontage* Montage, bool bInterrupted)
{
	const UEquipmentFragment_AnimationLayers* Fragment = FindAnimationFragment();
	if (Phase != EPhase::Reloading || !Fragment || !Montage || Montage != ReloadMontage.Get())
	{
		return;
	}

	// Close the action from where it was left open
	Phase = EPhase::Closing;
	UnbindMontageEvents(CurrentActorInfo);
	PlayCycleMontage(Fragment->CycleActionOpenTime);
}

void UGameplayAbility_RangedWeapon_CycleAction::UnbindMontageEvents(const FGameplayAbilityActorInfo* ActorInfo)
{
	if (UAnimInstance* AnimInstance = ActorInfo ? ActorInfo->GetAnimInstance() : nullptr)
	{
		AnimInstance->OnMontageStarted.RemoveDynamic(this, &ThisClass::OnAnyMontageStarted);
		AnimInstance->OnMontageBlendingOut.RemoveDynamic(this, &ThisClass::OnAnyMontageBlendingOut);
	}
	ReloadMontage.Reset();
}

void UGameplayAbility_RangedWeapon_CycleAction::PlayCycleMontage(float StartTimeSeconds)
{
	UAbilityTask_PlayMontageAndWait* MontageTask = UAbilityTask_PlayMontageAndWait::CreatePlayMontageAndWaitProxy(
		this, NAME_None, FindAnimationFragment()->CycleActionMontage, MontagePlayRate, NAME_None, true, 1.0f, StartTimeSeconds);
	// Firing is allowed again once the montage starts blending out: by then the action is closed
	MontageTask->OnBlendOut.AddDynamic(this, &ThisClass::OnMontageFinished);
	MontageTask->OnCompleted.AddDynamic(this, &ThisClass::OnMontageFinished);
	MontageTask->OnInterrupted.AddDynamic(this, &ThisClass::OnMontageInterrupted);
	MontageTask->OnCancelled.AddDynamic(this, &ThisClass::OnMontageInterrupted);
	MontageTask->ReadyForActivation();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnMontageFinished()
{
	EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, false);
}

void UGameplayAbility_RangedWeapon_CycleAction::OnMontageInterrupted()
{
	// The reload we started cuts the montage off on purpose: wait for it to blend out, then close
	if (Phase == EPhase::Reloading)
	{
		return;
	}

	EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, true);
}

void UGameplayAbility_RangedWeapon_CycleAction::EndAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo,
	bool bReplicateEndAbility,
	bool bWasCancelled
)
{
	SetReloadsBlocked(false);
	UnbindMontageEvents(ActorInfo);
	Phase = EPhase::Idle;

	Super::EndAbility(Handle, ActorInfo, ActivationInfo, bReplicateEndAbility, bWasCancelled);
}

void UGameplayAbility_RangedWeapon_CycleAction::SetReloadsBlocked(bool bBlocked)
{
	if (bBlocked == bReloadsBlocked || ReloadAbilityTags.IsEmpty())
	{
		return;
	}

	if (UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo())
	{
		if (bBlocked)
		{
			ASC->BlockAbilitiesWithTags(ReloadAbilityTags);
		}
		else
		{
			ASC->UnBlockAbilitiesWithTags(ReloadAbilityTags);
		}
		bReloadsBlocked = bBlocked;
	}
}

const UEquipmentFragment_AnimationLayers* UGameplayAbility_RangedWeapon_CycleAction::FindAnimationFragment() const
{
	const UEquipmentItemInstance* Equipment = GetAssociatedEquipment();
	return Equipment ? Equipment->FindFragmentByClass<UEquipmentFragment_AnimationLayers>() : nullptr;
}
