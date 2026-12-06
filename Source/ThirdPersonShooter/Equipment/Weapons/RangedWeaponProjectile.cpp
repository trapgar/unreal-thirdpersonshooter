#include "Equipment/Weapons/RangedWeaponProjectile.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"
#include "Inventory/InventoryItemInstance.h"
#include "Components/SphereComponent.h"
#include "Engine/World.h"
#include "TimerManager.h"
#include "AbilitySystemGlobals.h"
#include "ThirdPersonShooterGameplayTags.h"
#include "GameplayCueFunctionLibrary.h"
#include "Kismet/GameplayStatics.h"
#include "CoreMinimal.h"
#include "CustomLogChannels.h"

static FName NAME_ProjectileCollisionProfile(TEXT("Projectile"));

ARangedWeaponProjectile::ARangedWeaponProjectile()
{
	RootComponent = CollisionVolume = CreateDefaultSubobject<USphereComponent>(TEXT("CollisionVolume"));

	CollisionVolume->SetSphereRadius(1.0f);
	CollisionVolume->SetCollisionProfileName(NAME_ProjectileCollisionProfile);
	CollisionVolume->SetWalkableSlopeOverride(FWalkableSlopeOverride(WalkableSlope_Unwalkable, 0.f));
	CollisionVolume->CanCharacterStepUpOn = ECB_No;
	CollisionVolume->bReturnMaterialOnMove = true;

	ProjectileMovementComponent = CreateDefaultSubobject<UProjectileMovementComponent>(TEXT("ProjectileMovementComponent"));
	ProjectileMovementComponent->UpdatedComponent = CollisionVolume;
	ProjectileMovementComponent->bRotationFollowsVelocity = true;
	ProjectileMovementComponent->bShouldBounce = false;

	InitialLifeSpan = 3.0f;
	bReplicates = true;

	// Ticks only while the muzzle visual blend runs (see BeginPlay).
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;

	CollisionVolume->OnComponentHit.AddDynamic(this, &ARangedWeaponProjectile::OnHit);
}

void ARangedWeaponProjectile::OnConstruction(const FTransform & Transform)
{
	Super::OnConstruction(Transform);

	StartingLocation = Transform.GetLocation();

	if (Weapon)
	{
		// 60000.0 cm/s
		// 60.0 m/s
		ProjectileMovementComponent->InitialSpeed = Weapon->MuzzleVelocity * 100;
		ProjectileMovementComponent->MaxSpeed = Weapon->MuzzleVelocity * 100;
		ProjectileMovementComponent->ProjectileGravityScale *= Weapon->GravityScale;
	}
}

void ARangedWeaponProjectile::BeginPlay()
{
	Super::BeginPlay();

	// Shots spawn on the crosshair ray rather than at the muzzle. Shift the visuals back to the muzzle and let
	// them slide onto the real path over MuzzleVisualBlendDistance, so the shot still reads as leaving the barrel.
	if (MuzzleVisualBlendDistance <= 0.0f)
	{
		return;
	}

	FVector MuzzleLocation;

	if (!FindMuzzleLocation(MuzzleLocation))
	{
		return;
	}

	const FVector Offset = MuzzleLocation - GetActorLocation();

	// Nothing to hide (spawned at the muzzle), or too far to be a real muzzle offset (spawned by something else).
	constexpr double MinOffset = 1.0;
	constexpr double MaxOffset = 200.0;

	if (Offset.SizeSquared() < FMath::Square(MinOffset) || Offset.SizeSquared() > FMath::Square(MaxOffset))
	{
		return;
	}

	for (USceneComponent* Child : CollisionVolume->GetAttachChildren())
	{
		if (Child)
		{
			VisualComponents.Add(Child);
			VisualComponentBaseLocations.Add(Child->GetRelativeLocation());
		}
	}

	if (VisualComponents.IsEmpty())
	{
		return;
	}

	MuzzleVisualOffset = Offset;
	bBlendingMuzzleVisuals = true;
	ApplyMuzzleVisualOffset(1.0f);

	// Run after the movement component so each frame's offset matches that frame's position and rotation.
	bTickEnabledBeforeBlend = IsActorTickEnabled();
	AddTickPrerequisiteComponent(ProjectileMovementComponent);
	SetActorTickEnabled(true);
}

void ARangedWeaponProjectile::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!bBlendingMuzzleVisuals)
	{
		return;
	}

	const double Travelled = FVector::Dist(GetActorLocation(), StartingLocation);
	const float Alpha = 1.0f - FMath::Clamp(static_cast<float>(Travelled / MuzzleVisualBlendDistance), 0.0f, 1.0f);

	ApplyMuzzleVisualOffset(Alpha);

	if (Alpha <= 0.0f)
	{
		bBlendingMuzzleVisuals = false;

		if (!bTickEnabledBeforeBlend)
		{
			SetActorTickEnabled(false);
		}
	}
}

bool ARangedWeaponProjectile::FindMuzzleLocation(FVector& OutLocation) const
{
	static const FName NAME_Muzzle(TEXT("Muzzle"));

	if (!Weapon)
	{
		return false;
	}

	// Same lookup the fire ability uses: the equipment's spawned actor, else the inventory item's.
	AActor* WeaponActor = Weapon->FindSpawnedActorByClass<AActor>();

	if (!WeaponActor)
	{
		if (UInventoryItemInstance* Item = Weapon->GetAssociatedItem())
		{
			WeaponActor = Item->FindSpawnedActorByClass<AActor>();
		}
	}

	USceneComponent* WeaponRoot = WeaponActor ? WeaponActor->GetRootComponent() : nullptr;

	if (!WeaponRoot || !WeaponRoot->DoesSocketExist(NAME_Muzzle))
	{
		return false;
	}

	OutLocation = WeaponRoot->GetSocketLocation(NAME_Muzzle);
	return true;
}

void ARangedWeaponProjectile::ApplyMuzzleVisualOffset(float Alpha)
{
	// The offset is in world space; the children sit in the collision volume's space, which turns with velocity.
	const FVector LocalOffset = CollisionVolume->GetComponentTransform().InverseTransformVectorNoScale(MuzzleVisualOffset * Alpha);

	for (int32 Index = 0; Index < VisualComponents.Num(); ++Index)
	{
		if (USceneComponent* Visual = VisualComponents[Index].Get())
		{
			Visual->SetRelativeLocation(VisualComponentBaseLocations[Index] + LocalOffset);
		}
	}
}

FGameplayEffectContextHandle ARangedWeaponProjectile::MakeEffectContext() const
{
	AActor* AsInstigator = GetInstigator();
	check(AsInstigator);

	UAbilitySystemComponent* ASC;

	if (IAbilitySystemInterface* Abilitor = Cast<IAbilitySystemInterface>(AsInstigator))
	{
		ASC = Abilitor->GetAbilitySystemComponent();
	}
	else
	{
		ASC = AsInstigator->FindComponentByClass<UAbilitySystemComponent>();
	}

	if (ASC)
	{
		FGameplayEffectContextHandle ContextHandle = ASC->MakeEffectContext();
		FModularGameplayEffectContext* EffectContext = FModularGameplayEffectContext::ExtractEffectContext(ContextHandle);
		const UObject* Source = Cast<const UObject>(Weapon);

		check(EffectContext);
		check(Source);

		EffectContext->AddInstigator(AsInstigator, AsInstigator);
		EffectContext->AddSourceObject(Source);
		EffectContext->AddOrigin(StartingLocation);

		if (const IModularAbilityAttenuatorInterface* Attenuator = Cast<const IModularAbilityAttenuatorInterface>(Source))
		{
			EffectContext->SetAbilityAttenuator(Attenuator, 0.0f);
		}

		return ContextHandle;
	}
	else
	{
		UE_LOG(LogAbilities, Warning, TEXT("ARangedWeaponProjectile::MakeEffectContext failed to find ASC - EffectContext will be empty."));
		return FGameplayEffectContextHandle();
	}
}

void ARangedWeaponProjectile::OnHit(UPrimitiveComponent* HitComp, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit)
{
	K2_OnHit(HitComp, OtherActor, OtherComp, NormalImpulse, Hit);

	FGameplayEffectContextHandle GE_Handle_Damage = MakeEffectContext();

	// is damageable - add the GameplayEffect
	if (UAbilitySystemComponent* ASC = OtherActor->GetComponentByClass<UAbilitySystemComponent>())
	{
		GE_Handle_Damage.AddHitResult(Hit, /*bReset=*/true);

		// May not have a value if it doesn't apply direct damage (e.g.: grenade launcher)
		if (Weapon->DamageType)
		{
			if (HasAuthority())
			{
				UAbilitySystemComponent* MyASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(GetInstigator());
				FGameplayEffectSpecHandle GE_Spec_Handle = MyASC->MakeOutgoingSpec(Weapon->DamageType, /*Level=*/0.0f, GE_Handle_Damage);
				GE_Spec_Handle.Data.Get()->SetSetByCallerMagnitude(ThirdPersonShooterGameplayTags::SetByCaller_Damage, Weapon->SingleBulletDamage);

				MyASC->ApplyGameplayEffectSpecToTarget(*GE_Spec_Handle.Data.Get(), ASC);
			}
		}
	}

	FGameplayCueParameters GCN_Params = UGameplayCueFunctionLibrary::MakeGameplayCueParametersFromHitResult(Hit);
	GCN_Params.Instigator = GetInstigator();
	GCN_Params.EffectCauser = this;
	GCN_Params.EffectContext = GE_Handle_Damage;

	// Burst to tell anyone listening we hit something
	UGameplayCueFunctionLibrary::ExecuteGameplayCueOnActor(
		this,
		ThirdPersonShooterGameplayTags::GameplayCue_Projectile_Impact,
		GCN_Params
	);

	// Destroy/Ignore based on the physical material of the object we hit
	switch (UGameplayStatics::GetSurfaceType(Hit))
	{
	// Character
	case EPhysicalSurface::SurfaceType1:
	// Concrete
	case EPhysicalSurface::SurfaceType2:
	// Glass
	case EPhysicalSurface::SurfaceType3:
	// Metal
	case EPhysicalSurface::SurfaceType4:
		// TODO: Allow for penetration with char, glass, thin wood, etc.
		Destroy();
		break;
	default:
		Destroy();
		break;
	}

	// Only add impulse and destroy projectile if we hit a physics object
	if ((OtherActor != nullptr) && (OtherActor != this) && (OtherComp != nullptr) && OtherComp->IsSimulatingPhysics())
	{
		// TODO: calculate force based on mass & velocity, keeping in mind it will probably just tear right through the obj
		OtherComp->AddImpulseAtLocation(GetVelocity() * 0.5f, GetActorLocation());
	}

	// If the other actor can be damaged, apply damage
	if (OtherActor != nullptr && OtherActor->CanBeDamaged())
	{
		if (HasAuthority())
		{
			UGameplayStatics::ApplyDamage(OtherActor, Weapon->SingleBulletDamage, GetInstigatorController(), this, UDamageType::StaticClass());
		}
	}
}
