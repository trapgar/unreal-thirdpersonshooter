#include "Equipment/Weapons/BulletPenetrationSettings.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(BulletPenetrationSettings)

UBulletPenetrationSettings::UBulletPenetrationSettings()
{
	CategoryName = TEXT("Game");

	// Surface names are set in Config/DefaultEngine.ini
	SurfaceResistance.Add(SurfaceType1, 0.1f);	// Character
	SurfaceResistance.Add(SurfaceType3, 0.5f);	// Glass
	SurfaceResistance.Add(SurfaceType5, 1.0f);	// Wood
}
