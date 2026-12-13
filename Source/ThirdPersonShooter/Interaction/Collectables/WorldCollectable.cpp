// Copyright Epic Games, Inc. All Rights Reserved.

#include "Interaction/Collectables/WorldCollectable.h"

#include "GameFramework/Controller.h"
#include "Interaction/InteractionQuery.h"
#include "Inventory/InventoryManagerComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(WorldCollectable)

void AWorldCollectable::GatherInteractionOptions(const FInteractionQuery& InteractQuery, FInteractionOptionBuilder& InteractionBuilder)
{
	FInteractionOption CollectOption = Option;

	// The inventory lives on the pawn; fall back to the controller in case it is ever moved there
	const UInventoryManagerComponent* Inventory = nullptr;
	if (const AActor* Avatar = InteractQuery.RequestingAvatar.Get())
	{
		Inventory = Avatar->FindComponentByClass<UInventoryManagerComponent>();
	}
	if (!Inventory)
	{
		if (const AController* Controller = InteractQuery.RequestingController.Get())
		{
			Inventory = Controller->FindComponentByClass<UInventoryManagerComponent>();
		}
	}

	// Without an inventory to check against, leave the option as authored rather than blocking it
	if (Inventory)
	{
		CollectOption.bBlocked = !UPickupableStatics::CanAddPickupToInventory(Inventory, TScriptInterface<IPickupable>(this));
	}

	InteractionBuilder.AddInteractionOption(CollectOption);
}
