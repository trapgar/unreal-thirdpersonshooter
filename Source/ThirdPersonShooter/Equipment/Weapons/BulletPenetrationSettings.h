#pragma once

#include "Engine/DeveloperSettings.h"
#include "Engine/EngineTypes.h"

#include "BulletPenetrationSettings.generated.h"

/**
 * UBulletPenetrationSettings
 *
 * How hard each surface is to shoot through. Shown in Project Settings under Game > Bullet Penetration.
 */
UCLASS(Config=Game, DefaultConfig, meta=(DisplayName="Bullet Penetration"))
class THIRDPERSONSHOOTER_API UBulletPenetrationSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	UBulletPenetrationSettings();

	// How dense each surface is to a bullet, relative to wood (1.0). A bullet gets twice as far through a surface at 0.5.
	// Weapons set how far they penetrate wood with PenetrationPower. Surfaces that aren't listed stop every bullet.
	UPROPERTY(Config, EditAnywhere, Category="Penetration", meta=(ClampMin=0.01f, UIMin=0.01f))
	TMap<TEnumAsByte<EPhysicalSurface>, float> SurfaceResistance;
};
