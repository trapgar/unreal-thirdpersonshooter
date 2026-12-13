#include "Inventory/InventoryManagerComponent.h"

#include "Engine/ActorChannel.h"
#include "GameFramework/GameplayMessageSubsystem.h"
#include "Inventory/InventoryItemDefinition.h"
#include "Inventory/InventoryItemDefinition_Ammunition.h"
#include "Inventory/InventoryItemInstance.h"
#include "Net/UnrealNetwork.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(InventoryManagerComponent)

class FLifetimeProperty;
struct FReplicationFlags;

UE_DEFINE_GAMEPLAY_TAG(TAG_Gameplay_Message_Inventory_StackChanged, "Gameplay.Message.Inventory.StackChanged");

// --------------------------------------------------------
// FInventoryEntry

FString FInventoryEntry::GetDebugString() const
{
	UInventoryItemDefinition* ItemDef = nullptr;
	if (Instance != nullptr)
	{
		ItemDef = Instance->GetItemDef();
	}

	return FString::Printf(TEXT("%s (%d x %s)"), *GetNameSafe(Instance), StackCount, *GetNameSafe(ItemDef));
}

// --------------------------------------------------------
// FInventoryList

void FInventoryList::BroadcastChangeMessage(UInventoryItemInstance* Instance, int32 OldCount, int32 NewCount)
{
	FInventoryChangedMessage Message;
	Message.Source = OwnerComponent;
	Message.Instance = Instance;
	Message.NewCount = NewCount;
	Message.Delta = NewCount - OldCount;

	UGameplayMessageSubsystem &MessageSystem = UGameplayMessageSubsystem::Get(OwnerComponent->GetWorld());
	MessageSystem.BroadcastMessage(TAG_Gameplay_Message_Inventory_StackChanged, Message);
}

static bool IsStackable(const UInventoryItemDefinition* ItemDef)
{
	// Ammunition never stays in the inventory (its count lives on PawnCombatSet), so it is never merged
	return ItemDef->MaxStackCount > 1 && !ItemDef->IsA<UInventoryItemDefinition_Ammunition>();
}

UInventoryItemInstance *FInventoryList::AddEntry(UInventoryItemDefinition* ItemDef, int32 StackCount, bool& bOutNewEntry)
{
	UInventoryItemInstance* Result = nullptr;
	bOutNewEntry = false;

	check(ItemDef != nullptr);
	check(OwnerComponent);

	AActor* OwningActor = OwnerComponent->GetOwner();
	check(OwningActor->HasAuthority());

	// Stackable items are identical, so they share one entry per definition, capped at MaxStackCount
	if (IsStackable(ItemDef))
	{
		for (FInventoryEntry& Entry : Entries)
		{
			if (Entry.Instance && Entry.Instance->GetItemDef()->GetClass() == ItemDef->GetClass())
			{
				const int32 OldCount = Entry.StackCount;
				Entry.StackCount = FMath::Clamp(OldCount + StackCount, OldCount, FMath::Max(OldCount, ItemDef->MaxStackCount));

				// MarkArrayDirty();
				if (Entry.StackCount != OldCount)
				{
					BroadcastChangeMessage(Entry.Instance, OldCount, Entry.StackCount);
				}

				return Entry.Instance;
			}
		}

		StackCount = FMath::Min(StackCount, ItemDef->MaxStackCount);
	}

	if (StackCount > 0)
	{
		bOutNewEntry = true;

		TSubclassOf<UInventoryItemInstance> InstanceType = UInventoryItemInstance::StaticClass();

		FInventoryEntry& NewEntry = Entries.AddDefaulted_GetRef();
		NewEntry.Instance = NewObject<UInventoryItemInstance>(OwnerComponent->GetOwner()); //@TODO: Using the actor instead of component as the outer due to UE-127172
		NewEntry.Instance->SetItemDef(ItemDef);

		// Ammunition doesn't keep its count on the entry: its refill fragment adds to a PawnCombatSet attribute that is
		// clamped to the matching MaxAmmoStackCount, so measure that attribute around the fragments to see how much
		// was really added.
		const bool bIsAmmunition = ItemDef->IsA<UInventoryItemDefinition_Ammunition>();
		const int32 AmmoBefore = bIsAmmunition
			? UWeaponAmmunitionFunctionLibrary::GetAmmunitionStackCount(NewEntry.Instance)
			: 0;

		for (UInventoryItemFragment* Fragment : ItemDef->Fragments)
		{
			if (Fragment != nullptr)
			{
				Fragment->OnInstanceCreated(NewEntry.Instance);
			}
		}

		const int32 AddedCount = bIsAmmunition
			? UWeaponAmmunitionFunctionLibrary::GetAmmunitionStackCount(NewEntry.Instance) - AmmoBefore
			: StackCount;

		NewEntry.StackCount = StackCount;
		Result = NewEntry.Instance;

		// MarkItemDirty(NewEntry);
		// Only announce what actually changed, so a pickup at its max count doesn't show up in the inventory feed
		if (AddedCount > 0)
		{
			BroadcastChangeMessage(Result, /*OldCount=*/0, /*NewCount=*/AddedCount);
		}
	}

	return Result;
}

void FInventoryList::RemoveEntry(UInventoryItemInstance *Instance)
{
	for (auto EntryIt = Entries.CreateIterator(); EntryIt; ++EntryIt)
	{
		FInventoryEntry& Entry = *EntryIt;
		if (Entry.Instance == Instance)
		{
			int32 OldCount = Entry.StackCount;
			Entry.StackCount -= 1;

			if (Entry.StackCount <= 0)
			{
				EntryIt.RemoveCurrent();
			}

			// MarkArrayDirty();
			BroadcastChangeMessage(Instance, /*OldCount=*/OldCount, /*NewCount=*/OldCount - 1);
		}
	}
}

TArray<FReadOnlyInventoryEntry> FInventoryList::GetAllItems() const
{
	TArray<FReadOnlyInventoryEntry> Results;
	Results.Reserve(Entries.Num());

	for (const FInventoryEntry &Entry : Entries)
	{
		if (Entry.Instance != nullptr) //@TODO: Would prefer to not deal with this here and hide it further?
		{
			FReadOnlyInventoryEntry CopiedEntry;
			CopiedEntry.Instance= Entry.Instance;
			CopiedEntry.StackCount = Entry.StackCount;
			Results.Add(CopiedEntry);
		}
	}

	return Results;
}

// --------------------------------------------------------
// UInventoryManagerComponent

UInventoryManagerComponent::UInventoryManagerComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
	, InventoryList(this)
{
	SetIsReplicatedByDefault(true);
	PrimaryComponentTick.bStartWithTickEnabled = false;
}

void UInventoryManagerComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);

	DOREPLIFETIME(ThisClass, InventoryList);
}

UInventoryItemInstance* UInventoryManagerComponent::AddItem(UInventoryItemDefinition* ItemDefinition, int32 StackCount)
{
	UInventoryItemInstance* Result = nullptr;
	if (ItemDefinition != nullptr)
	{
		bool bNewEntry = false;
		Result = InventoryList.AddEntry(ItemDefinition, StackCount, bNewEntry);

		// A merge into an existing stack isn't a new item: it's already replicated and already on the quickbar/belt
		if (Result != nullptr && bNewEntry)
		{
			if (IsUsingRegisteredSubObjectList() && IsReadyForReplication())
			{
				AddReplicatedSubObject(Result);
			}

			K2_OnItemAdded(Result);
		}
	}

	return Result;
}

UInventoryItemInstance* UInventoryManagerComponent::AddItemByDefinition(TSubclassOf<UInventoryItemDefinition> ItemDefinition, int32 StackCount)
{
	UInventoryItemInstance* ItemInstance = nullptr;
	
	if (ItemDefinition != nullptr)
	{
		ItemInstance = AddItem(ItemDefinition->GetDefaultObject<UInventoryItemDefinition>(), StackCount);
	}

	return ItemInstance;
}

void UInventoryManagerComponent::RemoveItem(UInventoryItemInstance* ItemInstance)
{
	if (ItemInstance != nullptr)
	{
		if (IsUsingRegisteredSubObjectList())
		{
			RemoveReplicatedSubObject(ItemInstance);
		}

		InventoryList.RemoveEntry(ItemInstance);
		K2_OnItemRemoved(ItemInstance);
	}
}

TArray<FReadOnlyInventoryEntry> UInventoryManagerComponent::GetAllItems() const
{
	return InventoryList.GetAllItems();
}

bool UInventoryManagerComponent::ReplicateSubobjects(UActorChannel* Channel, class FOutBunch* Bunch, FReplicationFlags* RepFlags)
{
	bool WroteSomething = Super::ReplicateSubobjects(Channel, Bunch, RepFlags);

	for (FInventoryEntry& Entry : InventoryList.Entries)
	{
		UInventoryItemInstance* Instance = Entry.Instance;

		if (IsValid(Instance))
		{
			WroteSomething |= Channel->ReplicateSubobject(Instance, *Bunch, *RepFlags);
		}
	}

	return WroteSomething;
}

UInventoryItemInstance* UInventoryManagerComponent::FindFirstItemByDefinition(TSubclassOf<UInventoryItemDefinition> ItemDef) const
{
	for (const FInventoryEntry& Entry : InventoryList.Entries)
	{
		UInventoryItemInstance* Instance = Entry.Instance;

		if (IsValid(Instance))
		{
			if (Instance->GetItemDef()->IsA(ItemDef))
			{
				return Instance;
			}
		}
	}

	return nullptr;
}

int32 UInventoryManagerComponent::GetItemStackCount(UInventoryItemInstance* ItemInstance) const
{
	for (const FInventoryEntry& Entry : InventoryList.Entries)
	{
		if (Entry.Instance == ItemInstance)
		{
			return Entry.StackCount;
		}
	}

	return 0;
}

int32 UInventoryManagerComponent::GetTotalItemCountByDefinition(TSubclassOf<UInventoryItemDefinition> ItemDef) const
{
	int32 TotalCount = 0;
	for (const FInventoryEntry& Entry : InventoryList.Entries)
	{
		UInventoryItemInstance* Instance = Entry.Instance;

		if (IsValid(Instance))
		{
			if (Instance->GetItemDef()->IsA(ItemDef))
			{
				TotalCount += Entry.StackCount;
			}
		}
	}

	return TotalCount;
}

int32 UInventoryManagerComponent::GetAddableStackCount(TSubclassOf<UInventoryItemDefinition> ItemDef, int32 StackCount) const
{
	if (ItemDef == nullptr || StackCount <= 0)
	{
		return 0;
	}

	const UInventoryItemDefinition* Def = GetDefault<UInventoryItemDefinition>(ItemDef);

	if (const UInventoryItemDefinition_Ammunition* AmmoDef = Cast<UInventoryItemDefinition_Ammunition>(Def))
	{
		// The refill fragment adds the definition's StackCount in rounds, clamped to the reserve maximum
		const int32 Room = UWeaponAmmunitionFunctionLibrary::GetAmmunitionRoom(GetOwner(), AmmoDef);
		return FMath::Clamp(AmmoDef->StackCount, 0, Room);
	}

	if (IsStackable(Def))
	{
		const int32 Room = Def->MaxStackCount - GetTotalItemCountByDefinition(ItemDef);
		return FMath::Clamp(StackCount, 0, Room);
	}

	return StackCount;
}

bool UInventoryManagerComponent::ConsumeItemsByDefinition(TSubclassOf<UInventoryItemDefinition> ItemDef, int32 NumToConsume)
{
	AActor* OwningActor = GetOwner();
	if (!OwningActor || !OwningActor->HasAuthority())
	{
		return false;
	}

	//@TODO: N squared right now as there's no acceleration structure
	int32 TotalConsumed = 0;
	while (TotalConsumed < NumToConsume)
	{
		if (UInventoryItemInstance* Instance = FindFirstItemByDefinition(ItemDef))
		{
			InventoryList.RemoveEntry(Instance);
			++TotalConsumed;
		}
		else
		{
			return false;
		}
	}

	return TotalConsumed == NumToConsume;
}

void UInventoryManagerComponent::ReadyForReplication()
{
	Super::ReadyForReplication();

	// Register existing ItemInstances
	if (IsUsingRegisteredSubObjectList())
	{
		for (const FInventoryEntry& Entry : InventoryList.Entries)
		{
			UInventoryItemInstance* Instance = Entry.Instance;

			if (IsValid(Instance))
			{
				AddReplicatedSubObject(Instance);
			}
		}
	}
}
