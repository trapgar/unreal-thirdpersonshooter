#include "GameplayAbility_RangedWeapon_CycleAction.h"

#include "AbilitySystemComponent.h"
#include "Abilities/Tasks/AbilityTask_PlayMontageAndWait.h"
#include "Abilities/Tasks/AbilityTask_WaitDelay.h"
#include "Abilities/Tasks/AbilityTask_WaitGameplayTag.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Equipment/EquipmentItemInstance.h"
#include "Equipment/Fragments/EquipmentFragment_AnimationLayers.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"
#include "Inventory/InventoryItemInstance.h"
#include "NativeGameplayTags.h"
#include "ThirdPersonShooterGameplayTags.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameplayAbility_RangedWeapon_CycleAction)

UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_CycleAction, "Ability.Type.Action.CycleAction");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_Reload, "Ability.Type.Action.Reload");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Weapon_NoFiring, "Ability.Weapon.NoFiring");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Ability_Type_Action_ADS_Scoped, "Ability.Type.Action.ADS.Scoped");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_InputTag_Weapon_Reload, "InputTag.Weapon.Reload");
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Event_Movement_Reload, "Event.Movement.Reload");

// On the inventory item from a shot until the action has been worked, so it survives putting the weapon away
UE_DEFINE_GAMEPLAY_TAG_STATIC(TAG_Equipment_Weapon_NeedsCycling, "Equipment.Weapon.NeedsCycling");

// How often to check whether whatever interrupted the cycle montage is done
static constexpr float RetryInterval = 0.1f;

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
	ActivationOwnedTags.AddTag(ThirdPersonShooterGameplayTags::Ability_Weapon_CyclingAction);

	ReloadEventTag = TAG_InputTag_Weapon_Reload;
	ReloadAbilityTags.AddTag(TAG_Ability_Type_Action_Reload);
	ScopedADSAbilityTags.AddTag(TAG_Ability_Type_Action_ADS_Scoped);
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

void UGameplayAbility_RangedWeapon_CycleAction::OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec)
{
	Super::OnGiveAbility(ActorInfo, Spec);

	// Item stat tags only exist on the server. For a remote player this asks their client to activate.
	const UInventoryItemInstance* Item = GetAssociatedItem();
	if (Item && Item->HasStatTag(TAG_Equipment_Weapon_NeedsCycling) && ActorInfo && ActorInfo->IsNetAuthority())
	{
		if (UAbilitySystemComponent* ASC = ActorInfo->AbilitySystemComponent.Get())
		{
			ASC->TryActivateAbility(Spec.Handle);
		}
	}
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

	// The last round: open the action, reload, then close it. Hold the reload off until the action is open:
	// a reload cancels scoped ADS, so the auto-reload would otherwise force the player out of it.
	// Without a shot to go by (resuming after a weapon swap), count the magazine.
	bResumed = !TriggerEventData;
	const UInventoryItemInstance* Item = GetAssociatedItem();
	const bool bLastRound = bResumed
		? Item && Item->GetStatTagStackCount(TAG_Equipment_Weapon_Ammunition) <= 0
		: TriggerEventData->EventMagnitude <= 0.0f;
	if (bLastRound && Fragment->CycleActionOpenTime > 0.0f)
	{
		Phase = EPhase::Opening;
		SetReloadsBlocked(true);
	}
	else
	{
		Phase = EPhase::Cycling;
	}

	SetNeedsCycling(true);

	if (bResumed)
	{
		// Any ADS still going belongs to the previous weapon
		OnADSEnded();
		return;
	}

	// Fires right away when not aiming
	UAbilityTask_WaitGameplayTagRemoved* ADSTask = UAbilityTask_WaitGameplayTagRemoved::WaitGameplayTagRemove(
		this, TAG_Movement_AimingDownSights, nullptr, true);
	ADSTask->Removed.AddDynamic(this, &ThisClass::OnADSEnded);
	ADSTask->ReadyForActivation();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnADSEnded()
{
	SetScopedADSBlocked(true);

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
	// Let these finish rather than cutting their montage off: the equip montage when resuming, and a manual reload
	// (which also ends scoped ADS)
	if (bResumed || IsReloading())
	{
		RetryCycleLater();
		return;
	}

	StartCycle();
}

void UGameplayAbility_RangedWeapon_CycleAction::RetryCycleLater()
{
	UAbilityTask_WaitDelay* RetryTask = UAbilityTask_WaitDelay::WaitDelay(this, RetryInterval);
	RetryTask->OnFinish.AddDynamic(this, &ThisClass::OnRetryCycle);
	RetryTask->ReadyForActivation();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnRetryCycle()
{
	if (IsReloading() || IsOtherMontagePlaying())
	{
		RetryCycleLater();
		return;
	}

	StartCycle();
}

bool UGameplayAbility_RangedWeapon_CycleAction::IsReloading() const
{
	const UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo();
	return ASC && ASC->HasMatchingGameplayTag(TAG_Event_Movement_Reload);
}

bool UGameplayAbility_RangedWeapon_CycleAction::IsOtherMontagePlaying() const
{
	const UEquipmentFragment_AnimationLayers* Fragment = FindAnimationFragment();
	const UAnimMontage* CycleMontage = Fragment ? Fragment->CycleActionMontage.Get() : nullptr;
	const UAnimInstance* AnimInstance = CurrentActorInfo ? CurrentActorInfo->GetAnimInstance() : nullptr;
	if (!CycleMontage || !AnimInstance)
	{
		return false;
	}

	// Only montages in the same slot group cut each other off
	return AnimInstance->MontageInstances.ContainsByPredicate([CycleMontage](const FAnimMontageInstance* Instance)
	{
		return Instance && Instance->IsActive() && Instance->Montage != CycleMontage
			&& Instance->Montage->GetGroupName() == CycleMontage->GetGroupName();
	});
}

void UGameplayAbility_RangedWeapon_CycleAction::StartCycle()
{
	PlayCycleMontage(Phase == EPhase::Closing ? FindAnimationFragment()->CycleActionOpenTime : 0.0f);

	if (Phase == EPhase::Opening)
	{
		const float Rate = FMath::Max(MontagePlayRate, UE_KINDA_SMALL_NUMBER);
		OpenTask = UAbilityTask_WaitDelay::WaitDelay(this, FindAnimationFragment()->CycleActionOpenTime / Rate);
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
		FinishCycle(true);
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
	MontageTask->OnCancelled.AddDynamic(this, &ThisClass::OnMontageFailedToPlay);
	MontageTask->ReadyForActivation();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnMontageFinished()
{
	FinishCycle(false);
}

void UGameplayAbility_RangedWeapon_CycleAction::OnMontageInterrupted()
{
	// The reload we started cuts the montage off on purpose: wait for it to blend out, then close
	if (Phase == EPhase::Reloading)
	{
		return;
	}

	if (OpenTask)
	{
		OpenTask->EndTask();
		OpenTask = nullptr;
	}

	// The action hasn't been worked yet: keep firing blocked and try again after whatever cut in. If the ability is
	// being cancelled, ending it cleans this task up.
	RetryCycleLater();
}

void UGameplayAbility_RangedWeapon_CycleAction::OnMontageFailedToPlay()
{
	// Retrying wouldn't help, and firing would stay blocked for good
	FinishCycle(true);
}

void UGameplayAbility_RangedWeapon_CycleAction::FinishCycle(bool bWasCancelled)
{
	SetNeedsCycling(false);
	EndAbility(CurrentSpecHandle, CurrentActorInfo, CurrentActivationInfo, true, bWasCancelled);
}

void UGameplayAbility_RangedWeapon_CycleAction::SetNeedsCycling(bool bNeedsCycling)
{
	UInventoryItemInstance* Item = GetAssociatedItem();
	if (!Item || !CurrentActorInfo || !CurrentActorInfo->IsNetAuthority() || Item->HasStatTag(TAG_Equipment_Weapon_NeedsCycling) == bNeedsCycling)
	{
		return;
	}

	if (bNeedsCycling)
	{
		Item->AddStatTagStack(TAG_Equipment_Weapon_NeedsCycling, 1);
	}
	else
	{
		Item->RemoveStatTagStack(TAG_Equipment_Weapon_NeedsCycling, 1);
	}
}

void UGameplayAbility_RangedWeapon_CycleAction::EndAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo,
	bool bReplicateEndAbility,
	bool bWasCancelled
)
{
	SetReloadsBlocked(false);
	SetScopedADSBlocked(false);
	UnbindMontageEvents(ActorInfo);
	OpenTask = nullptr;
	Phase = EPhase::Idle;

	Super::EndAbility(Handle, ActorInfo, ActivationInfo, bReplicateEndAbility, bWasCancelled);
}

void UGameplayAbility_RangedWeapon_CycleAction::SetReloadsBlocked(bool bBlocked)
{
	SetAbilitiesBlocked(ReloadAbilityTags, bBlocked, bReloadsBlocked);
}

void UGameplayAbility_RangedWeapon_CycleAction::SetScopedADSBlocked(bool bBlocked)
{
	SetAbilitiesBlocked(ScopedADSAbilityTags, bBlocked, bScopedADSBlocked);
}

void UGameplayAbility_RangedWeapon_CycleAction::SetAbilitiesBlocked(const FGameplayTagContainer& Tags, bool bBlocked, bool& bCurrentlyBlocked)
{
	if (bBlocked == bCurrentlyBlocked || Tags.IsEmpty())
	{
		return;
	}

	if (UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo())
	{
		if (bBlocked)
		{
			ASC->BlockAbilitiesWithTags(Tags);
		}
		else
		{
			ASC->UnBlockAbilitiesWithTags(Tags);
		}
		bCurrentlyBlocked = bBlocked;
	}
}

const UEquipmentFragment_AnimationLayers* UGameplayAbility_RangedWeapon_CycleAction::FindAnimationFragment() const
{
	const UEquipmentItemInstance* Equipment = GetAssociatedEquipment();
	return Equipment ? Equipment->FindFragmentByClass<UEquipmentFragment_AnimationLayers>() : nullptr;
}
