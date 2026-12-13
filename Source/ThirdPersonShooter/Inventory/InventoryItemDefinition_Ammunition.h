// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "InventoryItemDefinition.h"
#include "InventoryManagerComponent.h"
#include "AbilitySystemGlobals.h"
#include "NativeGameplayTags.h"
#include "GameplayAbilities/Attributes/PawnCombatSet.h"
#include "Kismet/GameplayStatics.h"
#include "ThirdPersonShooterGameplayTags.h"

#include "InventoryItemDefinition_Ammunition.generated.h"

THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Inventory_Item_Classification);
THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Inventory_Item_Classification_Ammunition);

/**
 * Definition type of an inventory item
 */
UCLASS(Blueprintable, DefaultToInstanced, EditInlineNew, Const, Abstract)
class UInventoryItemDefinition_Ammunition : public UInventoryItemDefinition
{
	GENERATED_BODY()

public:

	UInventoryItemDefinition_Ammunition(const FObjectInitializer& ObjectInitializer)
		: Super(ObjectInitializer)
	{
		StaticGameplayTags.AddTag(TAG_Inventory_Item_Classification_Ammunition);
	}

	// Gameplay tag of the weapon this ammo is for
	UPROPERTY(EditDefaultsOnly, Category = Inventory, meta = (Categories = "Item.Classification"))
	FGameplayTag WeaponClassification;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Inventory)
	TSubclassOf<UGameplayEffect> AmmunitionRefillOrSpendEffect;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = Inventory)
	int32 StackCount = 1;
};


// --------------------------------------------------------


// @TODO: Make into a subsystem instead?
UCLASS()
class UWeaponAmmunitionFunctionLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:

	/**
	 * Returns one line per ammunition type ("Rifle  90 / 210") read from the PawnCombatSet on Actor's ability system.
	 * Ammo pickups are removed from the inventory as soon as they refill these attributes, so this is the only place
	 * the reserve counts live. Actor may be the pawn or its controller.
	 */
	UFUNCTION(BlueprintCallable, BlueprintPure, Category = "Inventory|Ammunition")
	static FString GetAmmunitionDebugString(const AActor* Actor);

	// Rounds of AmmoDef's type that Actor (pawn or controller) can still take before hitting its reserve maximum
	static int32 GetAmmunitionRoom(const AActor* Actor, const UInventoryItemDefinition_Ammunition* AmmoDef);

	UFUNCTION(BlueprintCallable, BlueprintPure, Category = "Inventory|Ammunition")
	static const int32 GetAmmunitionStackCount(UInventoryItemInstance* ItemInstance)
	{
		if (const AActor* Instigator = ItemInstance->GetInstigator())
		{
			if (const UAbilitySystemComponent* ASC = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Instigator))
			{
				const UInventoryItemDefinition* ItemDef = ItemInstance->GetItemDef();

				// Weapon items carry their weapon classification in StaticGameplayTags; ammo items carry it in
				// WeaponClassification instead, so add it before resolving which ammo attribute to read.
				FGameplayTagContainer Tags = ItemDef->StaticGameplayTags;
				if (const UInventoryItemDefinition_Ammunition* AmmoDef = Cast<UInventoryItemDefinition_Ammunition>(ItemDef))
				{
					Tags.AddTag(AmmoDef->WeaponClassification);
				}

				return ASC->GetNumericAttribute(UPawnCombatSet::GetAttributeFromContainer(Tags));
			}
		}

		return 0;
	}

};
