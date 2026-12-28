#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

#include "AbilitySystemComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Equipment/Weapons/RangedWeaponItemInstance.h"
#include "Equipment/Weapons/RangedWeaponProjectile.h"
#include "GameFramework/Character.h"
#include "GameplayAbilities/ModularGameplayEffectContext.h"
#include "ThirdPersonShooterGameplayTags.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "Tests/AutomationCommon.h"

// Fires real projectiles at slabs of each surface, and at the mannequin, in an empty world.
// Run from the Session Frontend, or headless with -ExecCmds="Automation RunTests ThirdPersonShooter.Weapons; Quit"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRangedWeaponPenetrationTest, "ThirdPersonShooter.Weapons.Penetration", EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace
{
	struct FSlab
	{
		EPhysicalSurface Surface;
		float Thickness;
	};

	const TCHAR* RiflePath = TEXT("/Game/Items/Weapons/Rifle/B_RangedWeapon_Rifle.B_RangedWeapon_Rifle_C");
	constexpr float FirstSlabX = 500.0f;
	constexpr float SlabSpacing = 100.0f;
	constexpr float PassedX = 1000.0f;

	// Returns the damage scale of the projectile after the targets, or 0 if something stopped it
	float Shoot(FAutomationTestBase& Test, const TCHAR* ProjectilePath, float Power, const TArray<FSlab>& Slabs, TOptional<float> MannequinYaw = {}, bool bDiesWhenHit = false, float* OutAttenuation = nullptr)
	{
		FTestWorldWrapper Wrapper;
		if (!Wrapper.CreateTestWorld(EWorldType::Game) || !Wrapper.BeginPlayInTestWorld())
		{
			Wrapper.ForwardErrorMessages(&Test);
			return -1.0f;
		}

		UWorld* World = Wrapper.GetTestWorld();
		const FVector Muzzle(0.0f, 0.0f, 120.0f);
		bool bDied = false;

		for (int32 Index = 0; Index < Slabs.Num(); ++Index)
		{
			UPhysicalMaterial* Material = NewObject<UPhysicalMaterial>(World);
			Material->SurfaceType = Slabs[Index].Surface;

			AActor* Slab = World->SpawnActor<AActor>();
			UBoxComponent* Box = NewObject<UBoxComponent>(Slab);
			Box->SetBoxExtent(FVector(Slabs[Index].Thickness * 0.5f, 100.0f, 100.0f));
			Box->SetCollisionProfileName(TEXT("BlockAll"));
			Box->SetPhysMaterialOverride(Material);
			Box->SetWorldLocation(FVector(FirstSlabX + Index * SlabSpacing, 0.0f, Muzzle.Z));
			Slab->SetRootComponent(Box);
			Box->RegisterComponent();
		}

		if (MannequinYaw.IsSet())
		{
			AActor* Target = World->SpawnActor<AActor>();
			USkeletalMeshComponent* Mesh = NewObject<USkeletalMeshComponent>(Target);
			Mesh->SetSkeletalMesh(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Characters/Heroes/Mannequin/Meshes/SKM_Manny.SKM_Manny")));
			Mesh->SetCollisionProfileName(TEXT("Pawn_Mesh"));
			Mesh->SetWorldLocationAndRotation(FVector(FirstSlabX + Slabs.Num() * SlabSpacing, 0.0f, 0.0f), FRotator(0.0f, MannequinYaw.GetValue(), 0.0f));
			Target->SetRootComponent(Mesh);
			Mesh->RegisterComponent();

			if (bDiesWhenHit)
			{
				// Dying turns off the mesh's collision while the damage is still being applied
				UAbilitySystemComponent* TargetASC = NewObject<UAbilitySystemComponent>(Target);
				TargetASC->RegisterComponent();
				TargetASC->InitAbilityActorInfo(Target, Target);
				TargetASC->OnGameplayEffectAppliedDelegateToSelf.AddLambda([&Test, Mesh, &bDied, OutAttenuation](UAbilitySystemComponent*, const FGameplayEffectSpec& Spec, FActiveGameplayEffectHandle)
				{
					Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					bDied = true;

					if (const FModularGameplayEffectContext* Context = FModularGameplayEffectContext::ExtractEffectContext(Spec.GetContext()); Context && OutAttenuation)
					{
						*OutAttenuation = Context->GetPenetrationAttenuation();
					}

					// Penetration belongs in the context only; scaling the base damage as well would count it twice
					Test.TestEqual(TEXT("Base damage is not scaled"), Spec.GetSetByCallerMagnitude(ThirdPersonShooterGameplayTags::SetByCaller_Damage), GetDefault<URangedWeaponItemInstance>(LoadClass<URangedWeaponItemInstance>(nullptr, RiflePath))->SingleBulletDamage);
				});
			}
		}

		ACharacter* Shooter = World->SpawnActor<ACharacter>(FVector(-1000.0f, 0.0f, 0.0f), FRotator::ZeroRotator);
		UAbilitySystemComponent* ShooterASC = NewObject<UAbilitySystemComponent>(Shooter);
		ShooterASC->RegisterComponent();
		ShooterASC->InitAbilityActorInfo(Shooter, Shooter);

		UClass* WeaponClass = LoadClass<URangedWeaponItemInstance>(nullptr, RiflePath);
		UClass* ProjectileClass = LoadClass<ARangedWeaponProjectile>(nullptr, ProjectilePath);

		if (!Test.TestNotNull(TEXT("Weapon class"), WeaponClass) || !Test.TestNotNull(TEXT("Projectile class"), ProjectileClass))
		{
			return -1.0f;
		}

		// Hits have no surface type until the new world's physics scene has received its materials
		for (int32 Tick = 0; Tick < 10; ++Tick)
		{
			Wrapper.TickTestWorld();
		}

		URangedWeaponItemInstance* Weapon = NewObject<URangedWeaponItemInstance>(Shooter, WeaponClass);
		Weapon->PenetrationPower = Power;

		const FTransform SpawnTransform(FRotator::ZeroRotator, Muzzle);
		ARangedWeaponProjectile* Projectile = World->SpawnActorDeferred<ARangedWeaponProjectile>(ProjectileClass, SpawnTransform, Shooter, Shooter, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		Projectile->Weapon = Weapon;
		Projectile->FinishSpawning(SpawnTransform);

		TWeakObjectPtr<ARangedWeaponProjectile> WeakProjectile = Projectile;
		for (int32 Tick = 0; Tick < 20; ++Tick)
		{
			Wrapper.TickTestWorld();

			if (!WeakProjectile.IsValid())
			{
				return 0.0f;
			}
			if (WeakProjectile->GetActorLocation().X > PassedX)
			{
				Test.TestEqual(TEXT("Target died"), bDied, bDiesWhenHit);
				return WeakProjectile->GetDamageScale();
			}
		}

		Test.AddError(TEXT("Projectile neither passed the targets nor was destroyed"));
		return -1.0f;
	}
}

bool FRangedWeaponPenetrationTest::RunTest(const FString& Parameters)
{
	const TCHAR* Bullet = TEXT("/Game/Items/Weapons/Projectiles/B_Projectile_Bullet.B_Projectile_Bullet_C");
	const TCHAR* Pellet = TEXT("/Game/Items/Weapons/Projectiles/B_Projectile_Pellet.B_Projectile_Pellet_C");

	const EPhysicalSurface Character = SurfaceType1;
	const EPhysicalSurface Concrete = SurfaceType2;
	const EPhysicalSurface Glass = SurfaceType3;
	const EPhysicalSurface Metal = SurfaceType4;
	const EPhysicalSurface Wood = SurfaceType5;

	// Expected values follow from the resistances in UBulletPenetrationSettings
	TestEqual(TEXT("Nothing in the way"), Shoot(*this, Bullet, 8.0f, {}), 1.0f, 0.01f);
	TestEqual(TEXT("2 cm glass"), Shoot(*this, Bullet, 8.0f, { { Glass, 2.0f } }), 0.875f, 0.01f);
	TestEqual(TEXT("4 cm wood"), Shoot(*this, Bullet, 8.0f, { { Wood, 4.0f } }), 0.5f, 0.01f);
	TestEqual(TEXT("30 cm character"), Shoot(*this, Bullet, 8.0f, { { Character, 30.0f } }), 0.625f, 0.01f);
	TestEqual(TEXT("4 cm then 2 cm wood"), Shoot(*this, Bullet, 8.0f, { { Wood, 4.0f }, { Wood, 2.0f } }), 0.25f, 0.01f);
	TestEqual(TEXT("Pellet through 2 cm glass"), Shoot(*this, Pellet, 8.0f, { { Glass, 2.0f } }), 0.875f, 0.01f);

	TestEqual(TEXT("Marksman through 3 cm wood"), Shoot(*this, Bullet, 12.5f, { { Wood, 3.0f } }), 0.76f, 0.01f);
	TestEqual(TEXT("Wood thicker than the power"), Shoot(*this, Bullet, 8.0f, { { Wood, 20.0f } }), 0.0f);
	TestEqual(TEXT("Second sheet exceeds what is left"), Shoot(*this, Bullet, 8.0f, { { Wood, 5.0f }, { Wood, 5.0f } }), 0.0f);
	TestEqual(TEXT("Thin concrete"), Shoot(*this, Bullet, 8.0f, { { Concrete, 1.0f } }), 0.0f);
	TestEqual(TEXT("Thin metal"), Shoot(*this, Bullet, 8.0f, { { Metal, 1.0f } }), 0.0f);
	TestEqual(TEXT("No surface type"), Shoot(*this, Bullet, 8.0f, { { SurfaceType_Default, 1.0f } }), 0.0f);
	TestEqual(TEXT("No penetration power"), Shoot(*this, Bullet, 0.0f, { { Glass, 1.0f } }), 0.0f);

	// The mannequin mesh faces +Y, so these are a side-on shot that crosses both arms and a shot through the chest
	for (const float Yaw : { 0.0f, 90.0f })
	{
		const float DamageScale = Shoot(*this, Bullet, 8.0f, {}, Yaw);
		AddInfo(FString::Printf(TEXT("Damage scale after the mannequin at yaw %.0f: %.3f"), Yaw, DamageScale));
		TestTrue(TEXT("Mannequin is hit and passed through"), DamageScale > 0.0f && DamageScale < 1.0f);
	}

	const float ThroughKilled = Shoot(*this, Bullet, 8.0f, {}, 90.0f, /*bDiesWhenHit=*/ true);
	TestTrue(TEXT("A shot that kills still passes through"), ThroughKilled > 0.0f && ThroughKilled < 1.0f);

	float DirectAttenuation = 0.0f;
	Shoot(*this, Bullet, 8.0f, {}, 90.0f, true, &DirectAttenuation);
	TestEqual(TEXT("Direct hit carries full damage"), DirectAttenuation, 1.0f, 0.01f);

	float ThroughGlassAttenuation = 0.0f;
	Shoot(*this, Bullet, 8.0f, { { Glass, 2.0f } }, 90.0f, true, &ThroughGlassAttenuation);
	TestEqual(TEXT("Hit through glass carries the reduced damage"), ThroughGlassAttenuation, 0.875f, 0.01f);

	return true;
}

#endif
