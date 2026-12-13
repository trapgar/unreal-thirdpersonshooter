#include "InventoryItemDefinition_Ammunition.h"

#include "GameFramework/Controller.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(InventoryItemDefinition_Ammunition)

UE_DEFINE_GAMEPLAY_TAG(TAG_Inventory_Item_Classification, "Item.Classification");
UE_DEFINE_GAMEPLAY_TAG(TAG_Inventory_Item_Classification_Ammunition, "Item.Classification.Ammunition");

static const UAbilitySystemComponent* FindAbilitySystem(const AActor* Actor)
{
	const UAbilitySystemComponent* ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Actor);
	if (!ASC)
	{
		if (const AController* Controller = Cast<AController>(Actor))
		{
			ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Controller->GetPawn());
		}
	}

	return ASC;
}

int32 UWeaponAmmunitionFunctionLibrary::GetAmmunitionRoom(const AActor* Actor, const UInventoryItemDefinition_Ammunition* AmmoDef)
{
	const UAbilitySystemComponent* ASC = FindAbilitySystem(Actor);
	if (!ASC || !AmmoDef)
	{
		return 0;
	}

	const FGameplayTagContainer Tags(AmmoDef->WeaponClassification);
	const FGameplayAttribute CurrentAttribute = UPawnCombatSet::GetAttributeFromContainer(Tags);
	const FGameplayAttribute MaxAttribute = UPawnCombatSet::GetMaxAttributeFromContainer(Tags);
	if (!CurrentAttribute.IsValid() || !MaxAttribute.IsValid())
	{
		return 0;
	}

	const float Room = ASC->GetNumericAttribute(MaxAttribute) - ASC->GetNumericAttribute(CurrentAttribute);
	return FMath::Max(0, FMath::RoundToInt(Room));
}

FString UWeaponAmmunitionFunctionLibrary::GetAmmunitionDebugString(const AActor* Actor)
{
	const UAbilitySystemComponent* ASC = FindAbilitySystem(Actor);

	const UPawnCombatSet* CombatSet = ASC ? ASC->GetSet<UPawnCombatSet>() : nullptr;
	if (!CombatSet)
	{
		return TEXT("(no PawnCombatSet)\r\n");
	}

	struct FAmmoRow
	{
		const TCHAR* Name;
		float Current;
		float Max;
	};

	const FAmmoRow Rows[] = {
		{ TEXT("Rifle"),    CombatSet->GetAmmoStackCount_Rifle(),    CombatSet->GetMaxAmmoStackCount_Rifle() },
		{ TEXT("Shotgun"),  CombatSet->GetAmmoStackCount_Shotgun(),  CombatSet->GetMaxAmmoStackCount_Shotgun() },
		{ TEXT("Marksman"), CombatSet->GetAmmoStackCount_Marksman(), CombatSet->GetMaxAmmoStackCount_Marksman() },
		{ TEXT("Heavy"),    CombatSet->GetAmmoStackCount_Heavy(),    CombatSet->GetMaxAmmoStackCount_Heavy() },
		{ TEXT("Sidearm"),  CombatSet->GetAmmoStackCount_Sidearm(),  CombatSet->GetMaxAmmoStackCount_Sidearm() },
	};

	// B_InventoryManagerComponent's DEBUG Print Inventory writes RightPad(Name, 50) + "x" + Count, so its lines end at
	// column 52 for single-digit counts. Right-align the ammo values to that same column.
	constexpr int32 LineEndColumn = 52;

	FString Result;
	for (const FAmmoRow& Row : Rows)
	{
		const FString Value = FString::Printf(TEXT("%3d / %3d"), FMath::RoundToInt(Row.Current), FMath::RoundToInt(Row.Max));
		Result += FString(Row.Name).RightPad(FMath::Max(0, LineEndColumn - Value.Len()));
		Result += Value;
		Result += TEXT("\r\n");
	}

	return Result;
}
