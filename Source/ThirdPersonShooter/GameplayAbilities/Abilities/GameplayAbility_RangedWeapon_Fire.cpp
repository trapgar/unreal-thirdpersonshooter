#include "GameplayAbility_RangedWeapon_Fire.h"
#include "AbilitySystemComponent.h"
#include "Physics/CustomCollisionChannels.h"
#include "Inventory/InventoryItemInstance.h"
#include "Equipment/EquipmentManagerComponent.h"
#include "NativeGameplayTags.h"
#include "ThirdPersonShooterGameplayTags.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameplayMessageSubsystem.h"
#include "Messages/GameplayVerbMessage.h"
#include "Kismet/KismetMathLibrary.h"
#include "TimerManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameplayAbility_RangedWeapon_Fire)

UE_DEFINE_GAMEPLAY_TAG(TAG_Gameplay_Message_Weapon_Fired, "Gameplay.Message.Weapon.Fired");

static const FName NAME_Muzzle(TEXT("Muzzle"));

/**
 * Keeps Tags on the ASC for Duration seconds. GA_Weapon_Fire ends in the frame it activates, so on their own the
 * ability's ActivationOwnedTags (Event.Movement.WeaponFire) are gone again before the anim instance updates, and it
 * never raises the weapon to the aim pose while moving. Loose tags are counted, so each shot undoes only its own
 * and overlapping holds during automatic fire keep the tags on without a gap.
 */
static void HoldOwnedTagsUntilNextShot(UAbilitySystemComponent* ASC, const FGameplayTagContainer& Tags, float Duration)
{
	UWorld* World = ASC ? ASC->GetWorld() : nullptr;

	if (!World || Tags.IsEmpty())
	{
		return;
	}

	ASC->AddLooseGameplayTags(Tags);

	// Bound to the ASC, not the ability: unequipping removes the ability, and the tags must still be cleared
	FTimerHandle UnusedHandle;
	World->GetTimerManager().SetTimer(UnusedHandle, FTimerDelegate::CreateWeakLambda(ASC, [ASC, Tags]()
	{
		ASC->RemoveLooseGameplayTags(Tags);
	}), Duration, false);
}

void UGameplayAbility_RangedWeapon_Fire::OnGiveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec)
{
	Super::OnGiveAbility(ActorInfo, Spec);

	UInventoryItemInstance* Item = GetAssociatedItem();
	UEquipmentItemInstance* Equipment = GetAssociatedEquipment();

	check(Item);
	check(Equipment);

	UEquipmentItemDefinition* Definition = Equipment->GetItemDef();

	check(Definition);

	URangedWeaponItemInstance* RangedWeapon = GetAssociatedWeapon();

	check(RangedWeapon);

	if (AActor* EActor = Equipment->FindSpawnedActorByClass<AActor>())
	{
		WeaponComponent = EActor->GetRootComponent();
	}
	else if (AActor* IActor = Item->FindSpawnedActorByClass<AActor>())
	{
		WeaponComponent = IActor->GetRootComponent();
	}
}

void UGameplayAbility_RangedWeapon_Fire::OnRemoveAbility(const FGameplayAbilityActorInfo* ActorInfo, const FGameplayAbilitySpec& Spec)
{
	Super::OnRemoveAbility(ActorInfo, Spec);
}

bool UGameplayAbility_RangedWeapon_Fire::CanActivateAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayTagContainer* SourceTags,
	const FGameplayTagContainer* TargetTags,
	FGameplayTagContainer* OptionalRelevantTags
) const
{
	if (!Super::CanActivateAbility(Handle, ActorInfo, SourceTags, TargetTags, OptionalRelevantTags))
	{
		return false;
	}

	// The cycle ability also owns Ability.Weapon.NoFiring, but B_RangedWeapon removes that tag twice when another
	// montage cuts off the equip montage's blend out, as a cycle resuming after a weapon swap does
	const UAbilitySystemComponent* ASC = ActorInfo ? ActorInfo->AbilitySystemComponent.Get() : nullptr;
	if (ASC && ASC->HasMatchingGameplayTag(ThirdPersonShooterGameplayTags::Ability_Weapon_CyclingAction))
	{
		if (OptionalRelevantTags)
		{
			OptionalRelevantTags->AddTag(ThirdPersonShooterGameplayTags::Ability_ActivateFail_TagsBlocked);
		}

		return false;
	}

	const URangedWeaponItemInstance* RangedWeapon = GetAssociatedWeapon();

	// The server checks a remote client's predicted shots against its own clock, and network jitter can deliver
	// one a little early. Allow half an interval of slack there; NextFireTime still advances by a full interval
	// per shot, so the average rate can't exceed RoundsPerMinute.
	const bool bRemoteClientShot = ActorInfo && !ActorInfo->IsLocallyControlled();
	const double Tolerance = bRemoteClientShot ? RangedWeapon->GetFireInterval() * 0.5 : 0.0;

	if (!RangedWeapon->IsReadyToFire(Tolerance))
	{
		if (OptionalRelevantTags)
		{
			OptionalRelevantTags->AddTag(ThirdPersonShooterGameplayTags::Ability_ActivateFail_FireRate);
		}

		return false;
	}

	return true;
}

void UGameplayAbility_RangedWeapon_Fire::ActivateAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo,
	const FGameplayEventData* TriggerEventData
)
{
	if (CommitAbility(Handle, ActorInfo, ActivationInfo, nullptr))
	{
		HoldOwnedTagsUntilNextShot(ActorInfo->AbilitySystemComponent.Get(), ActivationOwnedTags, GetAssociatedWeapon()->GetFireInterval());

		Super::ActivateAbility(Handle, ActorInfo, ActivationInfo, TriggerEventData);

		URangedWeaponItemInstance* RangedWeapon = GetAssociatedWeapon();
		RangedWeapon->Fire();
		FGameplayVerbMessage Message;
		Message.Instigator = GetPawnFromActorInfo();
		Message.Target = RangedWeapon;
		Message.Magnitude = GetWorld()->GetTimeSeconds();

		UGameplayMessageSubsystem& MessageSystem = UGameplayMessageSubsystem::Get(this);
		MessageSystem.BroadcastMessage(TAG_Gameplay_Message_Weapon_Fired, Message);

		// Lets weapon follow-ups (e.g. UGameplayAbility_RangedWeapon_CycleAction) trigger off the shot. Sent while this
		// activation's prediction window is still open, so a locally predicted follow-up is predicted along with it.
		// EventMagnitude carries the rounds left in the magazine after this shot. The ammo cost is only applied on the
		// server, so a remote client's count hasn't dropped yet; count this shot there. A predicted follow-up passes
		// this payload to the server, so both sides decide from the same number.
		if (UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo())
		{
			int32 RoundsLeft = 0;
			if (const UInventoryItemInstance* Item = GetAssociatedItem())
			{
				RoundsLeft = Item->GetStatTagStackCount(TAG_Equipment_Weapon_Ammunition);
				if (!ActorInfo->IsNetAuthority())
				{
					RoundsLeft -= 1;
				}
			}

			FGameplayEventData Payload;
			Payload.EventTag = ThirdPersonShooterGameplayTags::GameplayEvent_Weapon_Fired;
			Payload.Instigator = GetAvatarActorFromActorInfo();
			Payload.OptionalObject = RangedWeapon;
			Payload.EventMagnitude = FMath::Max(RoundsLeft, 0);
			ASC->HandleGameplayEvent(Payload.EventTag, &Payload);
		}
	}
	else
	{
		constexpr bool bReplicateEndAbility = true;
		constexpr bool bWasCancelled = true;
		EndAbility(Handle, ActorInfo, ActivationInfo, bReplicateEndAbility, bWasCancelled);
	}
}

void UGameplayAbility_RangedWeapon_Fire::EndAbility(const FGameplayAbilitySpecHandle Handle,
	const FGameplayAbilityActorInfo* ActorInfo,
	const FGameplayAbilityActivationInfo ActivationInfo,
	bool bReplicateEndAbility,
	bool bWasCancelled
)
{
	Super::EndAbility(Handle, ActorInfo, ActivationInfo, bReplicateEndAbility, bWasCancelled);
}

void UGameplayAbility_RangedWeapon_Fire::OnAbilityFailedToActivate_Broadcast(const FGameplayTagContainer& FailedReason) const
{
	const UAbilitySystemComponent* ASC = GetAbilitySystemComponentFromActorInfo();
	if (ASC && ASC->HasMatchingGameplayTag(ThirdPersonShooterGameplayTags::Ability_Weapon_CyclingAction))
	{
		return;
	}

	Super::OnAbilityFailedToActivate_Broadcast(FailedReason);
}

FTransform UGameplayAbility_RangedWeapon_Fire::GetBaseProjectileSpawnTransform(float Radius, float MaxTraceDistanceInCm) const
{
	check(WeaponComponent);
	APawn* Pawn = GetPawnFromActorInfo();
	check(Pawn);

	AController* Controller = Pawn->Controller;
	check(Controller);

	FVector ViewLocation;
	FRotator ViewRotation;
	Controller->GetPlayerViewPoint(/*OutViewLocation*/ ViewLocation, /*OutViewRotation*/ ViewRotation);

	const FVector AimDirection = ViewRotation.Vector();
	const FTransform MuzzleTransform = WeaponComponent->GetSocketTransform(NAME_Muzzle, ERelativeTransformSpace::RTS_World);
	const FVector MuzzleLocation = MuzzleTransform.GetLocation();

	// The point on the crosshair ray level with the muzzle. Firing from here keeps every shot on the
	// crosshair no matter what is (or isn't) under it, and skips anything between the camera and the pawn.
	const double MuzzleDepth = FMath::Max(0.0, FVector::DotProduct(MuzzleLocation - ViewLocation, AimDirection));
	const FVector RayStart = ViewLocation + AimDirection * MuzzleDepth;

	const ECollisionChannel TraceChannel = Custom_TraceChannel_Projectile;
	FCollisionQueryParams TraceParams(SCENE_QUERY_STAT(GetBaseProjectileSpawnTransform), /*bTraceComplex=*/ true, /*IgnoreActor=*/ Pawn);

	if (AActor* WeaponActor = WeaponComponent->GetOwner())
	{
		TraceParams.AddIgnoredActor(WeaponActor);
	}

	// Is anything between the barrel and the crosshair ray?
	FHitResult BarrelHit;

	if (!GetWorld()->LineTraceSingleByChannel(BarrelHit, MuzzleLocation, RayStart, TraceChannel, TraceParams))
	{
		return FTransform(ViewRotation, RayStart);
	}

	// Blocked: fire from the muzzle at whatever the crosshair ray hits, so the obstruction takes the shot
	// instead of the projectile appearing on the far side of it.
	const FVector RayEnd = RayStart + AimDirection * MaxTraceDistanceInCm;
	FHitResult AimHit;
	bool bAimHit;

	if (Radius > 0.0f)
	{
		bAimHit = GetWorld()->SweepSingleByChannel(AimHit, RayStart, RayEnd, FQuat::Identity, TraceChannel, FCollisionShape::MakeSphere(Radius), TraceParams);
	}
	else
	{
		bAimHit = GetWorld()->LineTraceSingleByChannel(AimHit, RayStart, RayEnd, TraceChannel, TraceParams);
	}

	const FVector AimPoint = bAimHit ? FVector(AimHit.ImpactPoint) : RayEnd;
	const FVector BulletSpawnLocation = MuzzleLocation + MuzzleTransform.GetRotation().GetForwardVector() * 2.0f;
	const FRotator BulletSpawnRotation = UKismetMathLibrary::FindLookAtRotation(BulletSpawnLocation, AimPoint);

	return FTransform(BulletSpawnRotation, BulletSpawnLocation);
}

FVector UGameplayAbility_RangedWeapon_Fire::GetMuzzleLocation() const
{
	check(WeaponComponent);
	return WeaponComponent->GetSocketLocation(NAME_Muzzle);
}

FRotator UGameplayAbility_RangedWeapon_Fire::GetProjectileSpreadRotator() const
{
	APawn* Pawn = GetPawnFromActorInfo();
	check(Pawn);

	URangedWeaponItemInstance* RangedWeapon = GetAssociatedWeapon();
	float SpreadAngle = RangedWeapon->GetSpreadAngle();
	float Multiplier = RangedWeapon->GetSpreadAngleMultiplier();

	if (SpreadAngle == RangedWeapon->SpreadAngleBase && RangedWeapon->HasFirstShotAccuracy())
	{
		Multiplier = 0.0f;
	}

	float Accumulated = SpreadAngle;
	float Max = Accumulated * Multiplier;
	float Min = Max * -1;

	float Pitch = FMath::RandRange(Min, Max);
	float Yaw = FMath::RandRange(Min, Max);

	return FRotator(Pitch, Yaw, 0.0f);
}

FRotator UGameplayAbility_RangedWeapon_Fire::GetWeaponRecoilRotator() const
{
	APawn* Pawn = GetPawnFromActorInfo();
	check(Pawn);

	URangedWeaponItemInstance* RangedWeapon = GetAssociatedWeapon();
	float Multiplier = 1.0f;
	float RecoilPitch = RangedWeapon->RecoilPitch * FMath::FRandRange(0.9f, 1.0f) * -1.0f;
	float RecoilYaw = FMath::FRandRange(RangedWeapon->RecoilYawMin, RangedWeapon->RecoilYawMax);

	if (RangedWeapon->HasFirstShotAccuracy())
	{
		Multiplier = RangedWeapon->FirstShotRecoilMultiplier;
	}

	return FRotator(RecoilPitch * Multiplier, RecoilYaw * Multiplier, 0.0f);
}
