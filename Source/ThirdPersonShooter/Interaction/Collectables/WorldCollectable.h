// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "GameFramework/Actor.h"
#include "Interaction/WorldInteractable.h"
#include "Inventory/IPickupable.h"
#include "Inventory/InventoryItemDefinition.h"

#include "WorldCollectable.generated.h"

class UObject;
struct FInteractionQuery;

/**
 * AWorldCollectable
 * 
 * Allows an actor to be picked up by a user and added to an inventory / grant abilities.
 */
UCLASS(Abstract, Blueprintable)
class THIRDPERSONSHOOTER_API AWorldCollectable : public AWorldInteractable, public IPickupable
{
	GENERATED_BODY()

public:

	// Marks the option blocked when the requesting avatar's inventory has no room for anything in this pickup
	virtual void GatherInteractionOptions(const FInteractionQuery& InteractQuery, FInteractionOptionBuilder& InteractionBuilder) override;

	virtual FInventoryPickup GetPickupInventory() const override
	{
		return StaticInventory;
	};

protected:

	UPROPERTY(EditAnywhere, Category = Default)
	FInventoryPickup StaticInventory;
};
