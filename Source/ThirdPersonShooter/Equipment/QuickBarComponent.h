// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "Components/ControllerComponent.h"
#include "Equipment/EquipmentManagerComponent.h"
#include "Inventory/InventoryItemInstance.h"
#include "NativeGameplayTags.h"

#include "QuickBarComponent.generated.h"

class AActor;
class UEquipmentItemInstance;
class UEquipmentManagerComponent;
class UObject;
struct FFrame;

THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Gameplay_Message_QuickBar_SlotsChanged);
THIRDPERSONSHOOTER_API UE_DECLARE_GAMEPLAY_TAG_EXTERN(TAG_Gameplay_Message_QuickBar_ActiveIndexChanged);


// --------------------------------------------------------


USTRUCT(BlueprintType)
struct THIRDPERSONSHOOTER_API FQuickBarSlotsChangedMessage
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category=Inventory)
	UQuickBarComponent* Source = nullptr;

	UPROPERTY(BlueprintReadOnly, Category=Inventory)
	TArray<TObjectPtr<UInventoryItemInstance>> Slots;
};


// --------------------------------------------------------


USTRUCT(BlueprintType)
struct THIRDPERSONSHOOTER_API FQuickBarActiveIndexChangedMessage
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category=Inventory)
	UQuickBarComponent* Source = nullptr;

	UPROPERTY(BlueprintReadOnly, Category=Inventory)
	int32 ActiveIndex = 0;
};


// --------------------------------------------------------


/**
 * Component that lets the player cycle through a list of equipment items.
 * 
 * Equipping a new item will automatically unequip the currently equipped item.
 */
UCLASS(Blueprintable, HideCategories=("Component Tick", "Component Replication"), meta=(BlueprintSpawnableComponent))
class THIRDPERSONSHOOTER_API UQuickBarComponent : public UControllerComponent
{
	GENERATED_BODY()

public:
	UQuickBarComponent(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	// Get the owning player controller
	UFUNCTION(BlueprintCallable, Category="Controller")
	APlayerController* GetPlayerController() const { return GetController<APlayerController>(); }

	// Cycle the active quickbar slot forward
	UFUNCTION(BlueprintCallable, Category=Equipment)
	void CycleActiveSlotForward();

	// Cycle the active quickbar slot backward
	UFUNCTION(BlueprintCallable, Category=Equipment)
	void CycleActiveSlotBackward();

	// Set the active quickbar slot index
	UFUNCTION(Server, Reliable, BlueprintCallable, Category=Equipment)
	void SetActiveSlotIndex(int32 NewIndex);

	// Returns a list of all quickbar slots
	UFUNCTION(BlueprintCallable, BlueprintPure=false, Category="Equipment|QuickBar")
	TArray<UInventoryItemInstance*> GetSlots() const { return Slots; }

	// Returns the active quickbar slot index
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	int32 GetActiveSlotIndex() const { return ActiveSlotIndex; }

	// Returns the inventory item in the active quickbar slot
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	UInventoryItemInstance* GetActiveSlotItem() const;

	// Returns the equipment instance equipped from the active slot, or null when holstered or nothing is equipped. Only valid on the server: it isn't replicated.
	UFUNCTION(BlueprintCallable, BlueprintPure=false, Category=Equipment)
	UEquipmentItemInstance* GetEquippedItem() const { return EquippedItem; }

	// Unequips the active slot's item and leaves no slot active, as at the start. The item stays in its slot, so selecting or cycling to it draws it again.
	UFUNCTION(Server, Reliable, BlueprintCallable, Category=Equipment)
	void HolsterActiveSlot();

	// Returns the inventory item in the specified quickbar slot
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	UInventoryItemInstance* GetItemAtSlot(int32 SlotIndex) const { return Slots.IsValidIndex(SlotIndex) ? Slots[SlotIndex] : nullptr; };

	// Returns the next free quickbar slot
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	int32 GetNextFreeItemSlot() const;

	// Add an item to the specified quickbar slot
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly)
	void AddItemToSlot(int32 SlotIndex, UInventoryItemInstance* Item);

	// Remove an item from the specified quickbar slot
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly)
	UInventoryItemInstance* RemoveItemFromSlot(int32 SlotIndex);

	virtual void BeginPlay() override;

private:
	void UnequipItemInSlot();
	void EquipItemInSlot();

	UEquipmentManagerComponent* FindEquipmentManager() const
	{
		if (AController* OwnerController = Cast<AController>(GetOwner()))
		{
			if (APawn* Pawn = OwnerController->GetPawn())
			{
				return Pawn->FindComponentByClass<UEquipmentManagerComponent>();
			}
		}

		return nullptr;
	};

protected:
	UPROPERTY(EditDefaultsOnly, Category=Equipment)
	int32 NumberOfSlots = 5;

	UFUNCTION()
	void OnRep_Slots();

	UFUNCTION()
	void OnRep_ActiveSlotIndex();

private:
	UPROPERTY(ReplicatedUsing=OnRep_Slots)
	TArray<TObjectPtr<UInventoryItemInstance>> Slots;

	UPROPERTY(ReplicatedUsing=OnRep_ActiveSlotIndex)
	int32 ActiveSlotIndex = -1;

	UPROPERTY()
	TObjectPtr<UEquipmentItemInstance> EquippedItem;
};
