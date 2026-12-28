#pragma once

#include "NativeGameplayTags.h"
#include "Curves/CurveFloat.h"
#include "Templates/SubclassOf.h"
#include "Physics/PhysicalMaterialWithTags.h"
#include "Equipment/EquipmentItemInstance.h"
#include "RangedWeaponProjectile.h"
#include "UI/Equipment/WeaponReticleWidgetBase.h"
#include "GameplayAbilities/ModularAbilityAttenuatorInterface.h"
#include "GameFramework/GameplayMessageSubsystem.h"
#include "Messages/GameplayVerbMessage.h"

#include "RangedWeaponItemInstance.generated.h"

class USoundBase;


THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Equipment_Weapon_Ammunition);
THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Equipment_Weapon_MagazineSize);
THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Movement_AimingDownSights);


// --------------------------------------------------------


USTRUCT(BlueprintType)
struct THIRDPERSONSHOOTER_API FWeaponStatsChangedMessage
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	TObjectPtr<UEquipmentItemInstance> Owner = nullptr;

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	float TimeLastFired = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	float TimeLastEquipped = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	float SpreadAngle = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	float SpreadAngleMultiplier = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category=Weapon)
	bool bHas1InTheChamber = false;
};


// --------------------------------------------------------

UCLASS(Abstract)
class THIRDPERSONSHOOTER_API URangedWeaponItemInstance : public UEquipmentItemInstance, public IModularAbilityAttenuatorInterface
{
	GENERATED_BODY()

public:
	// The class of the widget to use for the reticle
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="HUD")
	TSubclassOf<UWeaponReticleWidgetBase> ReticleWidgetClass;

	// The sound to play when the weapon is fired. GCN_Weapon_Fired reads it from the cue's source object
	// (the firing weapon instance) and falls back to the default rifle shot when it is not set.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Audio")
	TObjectPtr<USoundBase> SoundToPlayOnFire = nullptr;

	// The sound to play when the weapon magazine is spent
	// @TODO: this may already be set by an AnimMontage notify
	// UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Audio")
	// USoundBase* SoundToPlayOnSpent = nullptr;

	// Initial velocity (in m/s) of the projectile on spawn
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="m/s"))
	float MuzzleVelocity = 650.0f;

	// Adjusts the scale of gravity applied to the projectile - 1.0f is 9.8 m/s^2
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ClampMin=0.0f, ClampMax=1.0f, UIMin=0.0f, UIMax=1.0f, ForceUnits="x"))
	float GravityScale = 1.0f;

	// How long (in seconds) a projectile flies before it despawns, if it doesn't hit anything first
	// Together with MuzzleVelocity this caps the weapon's reach, so keep it long enough to cover MaxDamageRange
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ClampMin=0.1f, UIMin=0.1f, ForceUnits="s"))
	float ProjectileLifeSpan = 1.0f;

	// How many centimeters of wood a bullet can penetrate before it stops. Damage falls evenly over that distance: halfway
	// through, half is left. Zero stops the bullet at the first thing it hits.
	// Other materials are adjusted by how dense they are to a bullet relative to wood, e.g. it gets twice as far through
	// glass at 0.5. Set these in Project Settings > Game > Bullet Penetration. Unlisted materials stop every bullet
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="cm"))
	float PenetrationPower = 6.7f;

	// A curve that maps the distance (in m) to a multiplier on the base damage from the associated gameplay effect
	// If there is no data in this curve, then the weapon is assumed to have no damage falloff with distance
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ForceUnits="m"))
	FRuntimeFloatCurve DistanceDamageFalloff;

	// Sphere radius for the fallback aim trace (0.0 uses a line trace). Only used when the barrel is blocked from
	// the crosshair ray and the shot is fired from the muzzle instead; it widens what that trace can pick as the
	// aim point. It does not affect hit detection: projectiles collide using their own CollisionVolume radius.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="cm"))
	float BulletTraceSweepRadius = 1.0f;

	// The maximum distance (in meters) at which this weapon can deal damage - used for initial line trace
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(ForceUnits="m"))
	float MaxDamageRange = 500.0f;

	// Bullet actor class definition to spawn on weapon fire
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics")
	TSubclassOf<ARangedWeaponProjectile> ProjectileToSpawn;

	// Flag indicating if the 1st shot of a heat should be perfectly accurate or not (0 spread applied)
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ballistics", meta=(DisplayName="Has Perfect First Shot Accuracy?"))
	bool bHasFirstShotAccuracy = false;

	// Applied damage type on hit
	// TODO: Should this be an attribute of the projectile instead?
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Effects")
	TSubclassOf<UGameplayEffect> DamageType;

	// Base amount of damage to apply to a on projectile hit
	// This is pre-multipliers (e.g. damage falloff, headshot, etc.)
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Effects", meta=(ClampMin=0.0f, UIMin=0.0f))
	float SingleBulletDamage = 18.5f;

	// List of special tags that affect how damage is dealt
	// These tags will be compared to tags in the physical material of the thing being hit
	// If more than one tag is present, the multipliers will be combined multiplicatively
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Effects", meta=(Categories="Gameplay.Zone", ForceForceUnits="x"))
	TMap<FGameplayTag, float> DamageZoneMultipliers;

	// Max rate of fire in rounds per minute
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling", meta=(ClampMin=1.0f, UIMin=1.0f, ForceUnits="rpm"))
	float RoundsPerMinute = 750.0f;

	// List of available fire modes the player can cycle through (e.g. single, semi-auto, full-auto, etc.)
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling", meta=(Categories="Equipment.Weapon.Mode"))
	FGameplayTagContainer FireModes;

	// Base spread angle in degrees
	// This is the initial spread angle all the multipliers are applied to
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="deg"))
	float SpreadAngleBase = 1.0f;

	// Spread angle multiplier in degrees while aiming down sight
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float SpreadAngleMultiplier_AimDownSight = 0.2f;

	// Spread angle penalty multiplier while hip firing
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float SpreadAngleMultiplier_HipFire = 3.5f;

	// Spread angle penalty multiplier while moving
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float SpreadAngleMultiplier_Crouching = 0.85f;

	// Spread angle penalty multiplier while moving
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float SpreadAngleMultiplier_Moving = 1.1667f;

	// Spread angle penalty multiplier while moving
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float SpreadAngleMultiplier_Falling = 2.0f;

	// Angle in degrees to increase the spread by on every shot
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="deg"))
	float SpreadAngleAccumulationPerShot = 0.098f;

	// Angle in degrees to decrease the spread by per second
	// @note this does not get applied until the weapon has not been fired for 60s / `RoundsPerMinute` * 1.2s
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Spread", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="deg"))
	float SpreadAngleAccumulationDecayPerSecond = 11.1f;

	// Max recoil pitch angle in degrees
	// @note this will be applied as `RecoilPitch * FMath::RandRange(0.9f, 1.0f)`
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Recoil", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="deg"))
	float RecoilPitch = 0.32f;

	// Min recoil yaw angle in degrees
	// @note horizontal recoil is applied as `FMath::RandRange(RecoilYawMin, RecoilYawMax)`
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Recoil", meta=(ClampMax=0.0f, UIMax=0.0f, ForceUnits="deg"))
	float RecoilYawMin = -0.12f;

	// Max recoil yaw angle in degrees
	// @note horizontal recoil is applied as `FMath::RandRange(RecoilYawMin, RecoilYawMax)`
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Recoil", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="deg"))
	float RecoilYawMax = 0.28f;

	// Additional recoil multiplier applied to the first shot of the heat
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Handling|Recoil", meta=(ClampMin=0.0f, UIMin=0.0f, ForceUnits="x"))
	float FirstShotRecoilMultiplier = 2.3f;

	// Max number of bullets the magazine can hold
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ammunition", meta=(ClampMin=1, UIMin=1))
	int32 MagazineSize = 30;

	// Number of bullets to fire in a single cartridge (typically 1, but may be more for shotguns)
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ammunition", meta=(ClampMin=1, UIMin=1))
	int32 BulletsPerCartridge = 1;

	// Flag indicating if the gun can hold an additional round in the chamber when at max capacity
	// (e.g.: an M16 can hold 30+1 bullets, while a .44 Magnum can hold at most 6)
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Ammunition", meta=(DisplayName="Can Hold 1 in the Chamber?"))
	bool bCanHold1InTheChamber = true;

public:

	// Seconds between shots at RoundsPerMinute
	double GetFireInterval() const { return 60.0 / RoundsPerMinute; }

	// True once the fire interval has passed since the last shot. Tolerance lets a shot through that many
	// seconds early, which the server uses for remote clients whose fire requests arrive with network jitter.
	bool IsReadyToFire(double Tolerance = 0.0) const { return GetWorld()->GetTimeSeconds() >= NextFireTime - Tolerance; }

	void Fire()
	{
		const UWorld* World = GetWorld();
		const double Now = World->GetTimeSeconds();

		// Schedule the next shot from when this one was due, not from now. Abilities can only activate on frame
		// boundaries, so a held trigger fires up to one frame late; carrying that lateness over keeps the average
		// rate at RoundsPerMinute. A shot more than a frame late is a new trigger pull, so it starts from now.
		const bool bOnSchedule = (Now - NextFireTime) <= World->GetDeltaSeconds();
		NextFireTime = (bOnSchedule ? NextFireTime : Now) + GetFireInterval();

		TimeLastFired = Now;
		AccumulatedSpreadAngle += SpreadAngleAccumulationPerShot;
		bHas1InTheChamber = GetAssociatedItem()->GetStatTagStackCount(TAG_Equipment_Weapon_Ammunition) > 0;
	};

	/** Returns World time that this weapon was last fired (returns 0 if never fired) */
	UFUNCTION(BlueprintCallable, Category="Weapon|Timing")
	float GetTimeLastFired() const { return TimeLastFired; }

	/** Returns World time tath this weapon was last equipped (returns 0 if never equipped) */
	UFUNCTION(BlueprintCallable, Category="Weapon|Timing")
	float GetTimeLastEquipped() const { return TimeLastEquipped; }

	/** Returns whether or not the weapon has a bullet in the chamber */
	UFUNCTION(BlueprintCallable, Category="Weapon|Ammunition", meta=(DisplayName="Has 1 in the Chamber?"))
	bool GetHas1InTheChamber() const { return bHas1InTheChamber; }

	/** Returns the current spread angle (0.0f = no spread) */
	UFUNCTION(BlueprintCallable, Category="Weapon|Spread")
	float GetSpreadAngle() const { return SpreadAngleBase + AccumulatedSpreadAngle; }

	UFUNCTION(BlueprintCallable, Category="Weapon|Spread")
	bool HasFirstShotAccuracy() const { return bApplyFirstShotAccuracy; }

	/** Returns the spread angle multiplier that should be applied to the base spread angle (1.0f = no spread) */
	UFUNCTION(BlueprintCallable, Category="Weapon|Spread")
	float GetSpreadAngleMultiplier() const { return bApplyFirstShotAccuracy ? 0.0f : AccumulatedSpreadAngleMultiplier; }

	// Returns a multiplier between 0 and 1 based on the distance from the target
	virtual float GetDistanceAttenuation(float Distance,
		const FGameplayTagContainer* SourceTags = nullptr,
		const FGameplayTagContainer* TargetTags = nullptr
	) const override
	{
		// curve is in multiplier / distance in meters, so we need to convert from cm
		const FRichCurve* Curve = DistanceDamageFalloff.GetRichCurveConst();
		return Curve->HasAnyData() ? Curve->Eval(Distance / 100.0f) : 1.0f;
	};
	// Returns a multiplier between 0 and 1 based on the physical material (e.g.: weak point etc)
	virtual float GetPhysicalMaterialAttenuation(const UPhysicalMaterial* PhysicalMaterial,
		const FGameplayTagContainer* SourceTags = nullptr,
		const FGameplayTagContainer* TargetTags = nullptr
	) const override
	{
		float CombinedMultiplier = 1.0f;
		if (const UPhysicalMaterialWithTags* PhysMatWithTags = Cast<const UPhysicalMaterialWithTags>(PhysicalMaterial))
		{
			for (const FGameplayTag MaterialTag : PhysMatWithTags->Tags)
			{
				if (const float* pTagMultiplier = DamageZoneMultipliers.Find(MaterialTag))
				{
					CombinedMultiplier *= *pTagMultiplier;
				}
			}
		}

		return CombinedMultiplier;
	};

public:

	// Need to override the tick function to update the spread decay
	void Tick(float DeltaSeconds);
	// Keep track of when the weapon is equipped for... reload purposes?
	virtual void OnEquipped() override;
	virtual void OnUnequipped() override;

	void SetAssociatedItem(UInventoryItemInstance* InSource)
	{
		Super::SetAssociatedItem(InSource);

		if (InSource)
		{
			InSource->AddStatTagStack(TAG_Equipment_Weapon_MagazineSize, MagazineSize);
		}
	};

private:

	// Updates the spread and returns true if the spread is at minimum
	bool UpdateSpread(float DeltaSeconds);

	// Updates the multipliers and returns true if they are at minimum
	bool UpdateMultipliers(float DeltaSeconds);

private:
	float TimeLastFired = 0.0f;
	float TimeLastEquipped = 0.0f;
	// World time when the next shot is allowed (see Fire())
	double NextFireTime = 0.0;
	// The current spread angle accumulated by automatic fire
	float AccumulatedSpreadAngle = 0.0f;
	float AccumulatedSpreadAngleMultiplier = 1.0f;
	bool bHas1InTheChamber = false;
	bool bApplyFirstShotAccuracy = false;
	float CurrentMultiplier_StandingStill = 1.0f;
	float CurrentMultiplier_Crouching = 1.0f;
	float CurrentMultiplier_Falling = 1.0f;
};
