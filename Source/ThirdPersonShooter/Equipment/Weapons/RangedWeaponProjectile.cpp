#include "Equipment/Weapons/RangedWeaponProjectile.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"
#include "Equipment/Weapons/BulletPenetrationSettings.h"
#include "Equipment/Weapons/RangedWeaponProjectileMovementComponent.h"
#include "Components/SphereComponent.h"
#include "PhysicsEngine/BodyInstance.h"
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

	ProjectileMovementComponent = CreateDefaultSubobject<URangedWeaponProjectileMovementComponent>(TEXT("ProjectileMovementComponent"));
	ProjectileMovementComponent->UpdatedComponent = CollisionVolume;
	ProjectileMovementComponent->bRotationFollowsVelocity = true;
	ProjectileMovementComponent->bShouldBounce = false;

	// Fallback for projectiles spawned without a weapon; OnConstruction replaces it with the weapon's ProjectileLifeSpan
	InitialLifeSpan = 3.0f;
	bReplicates = true;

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

		// AActor::BeginPlay starts the despawn timer from this
		InitialLifeSpan = Weapon->ProjectileLifeSpan;
		RemainingPenetrationPower = Weapon->PenetrationPower;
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
	// Read before TryPenetrate, which lowers it for whatever is hit next
	const float DamageScale = GetDamageScale();

	// Measure this before dealing damage: a killing hit can turn off the target's collision, leaving nothing to trace against
	const bool bPenetrated = TryPenetrate(Hit);

	K2_OnHit(HitComp, OtherActor, OtherComp, NormalImpulse, Hit);

	FGameplayEffectContextHandle GE_Handle_Damage = MakeEffectContext();

	// ExecutionCalculationDamage multiplies this in along with the distance and physical material attenuation
	if (FModularGameplayEffectContext* EffectContext = FModularGameplayEffectContext::ExtractEffectContext(GE_Handle_Damage))
	{
		EffectContext->SetPenetrationAttenuation(DamageScale);
	}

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

	if (!bPenetrated)
	{
		Destroy();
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
			UGameplayStatics::ApplyDamage(OtherActor, Weapon->SingleBulletDamage * DamageScale, GetInstigatorController(), this, UDamageType::StaticClass());
		}
	}
}

float ARangedWeaponProjectile::GetDamageScale() const
{
	return Weapon && Weapon->PenetrationPower > 0.0f ? RemainingPenetrationPower / Weapon->PenetrationPower : 1.0f;
}

bool ARangedWeaponProjectile::TryPenetrate(const FHitResult& Hit)
{
	UPrimitiveComponent* HitComponent = Hit.GetComponent();
	URangedWeaponProjectileMovementComponent* Movement = Cast<URangedWeaponProjectileMovementComponent>(ProjectileMovementComponent);

	// Starting inside something leaves no entry point to measure from
	if (RemainingPenetrationPower <= 0.0f || !HitComponent || !Movement || Hit.bStartPenetrating)
	{
		return false;
	}

	const EPhysicalSurface Surface = UGameplayStatics::GetSurfaceType(Hit);
	const float* Resistance = GetDefault<UBulletPenetrationSettings>()->SurfaceResistance.Find(Surface);
	const FVector Direction = Movement->Velocity.GetSafeNormal();

	if (!Resistance || *Resistance <= 0.0f || Direction.IsZero())
	{
		return false;
	}

	// Trace back from the deepest point the projectile could reach to find the far side. When the surface is thicker
	// than that, the trace starts inside it and either reports so, misses, or hits the entry face from behind.
	const FVector EntryPoint = Hit.ImpactPoint;
	const FVector DeepestPoint = EntryPoint + Direction * (RemainingPenetrationPower / *Resistance);
	FHitResult ExitHit;

	// On a skeletal mesh, only measure the body part that was hit. Tracing the whole mesh would count the gaps between
	// limbs, and could start inside another limb.
	const FBodyInstance* BodyPart = Hit.BoneName.IsNone() ? nullptr : HitComponent->GetBodyInstance(Hit.BoneName);
	const bool bFoundExit = BodyPart
		? BodyPart->LineTrace(ExitHit, DeepestPoint, EntryPoint, /*bTraceComplex=*/ false)
		: HitComponent->LineTraceComponent(ExitHit, DeepestPoint, EntryPoint, FCollisionQueryParams(SCENE_QUERY_STAT(TryPenetrate), /*bTraceComplex=*/ false));

	if (!bFoundExit
		|| ExitHit.bStartPenetrating
		|| FVector::DotProduct(ExitHit.ImpactNormal, Direction) <= 0.0)
	{
		return false;
	}

	RemainingPenetrationPower -= FVector::Distance(EntryPoint, ExitHit.ImpactPoint) * *Resistance;

	if (RemainingPenetrationPower <= 0.0f)
	{
		return false;
	}

	// Without this, one bullet could go on to hit the same character's other body parts and damage them again
	if (Surface == SurfaceType1 && Hit.GetActor())
	{
		CollisionVolume->IgnoreActorWhenMoving(Hit.GetActor(), true);
	}

	// Clear the exit face by the projectile's radius so the next move doesn't start inside it
	Movement->PassThroughHit(ExitHit.ImpactPoint + ExitHit.ImpactNormal * (CollisionVolume->GetScaledSphereRadius() + 0.5f));
	return true;
}
