#pragma once

#include "QuickBarComponent.h"

#include "BeltComponent.generated.h"


/**
 * Wrapper for QuickBarComponent that exposes the items that cycling next/previous would select,
 * for the belt HUD previews.
 *
 * Like CycleActiveSlotForward/Backward, these skip empty slots and wrap around the ends.
 *
 * @see UQuickBarComponent
 */
UCLASS(Blueprintable, meta=(BlueprintSpawnableComponent))
class THIRDPERSONSHOOTER_API UBeltComponent : public UQuickBarComponent
{
	GENERATED_BODY()

public:
	/**
	 * The item cycling backward would select. Null when there are fewer than 3 items: with 2, both
	 * directions land on the same item and the HUD shows it only once, as the next item.
	 */
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	UInventoryItemInstance* GetPreviousSlotItem()
	{
		return CountFilledSlots() < 3 ? nullptr : FindFilledSlotItem(-1);
	}

	/** The item cycling forward would select. Null when there is no other item to cycle to. */
	UFUNCTION(BlueprintCallable, BlueprintPure=false)
	UInventoryItemInstance* GetNextSlotItem()
	{
		return FindFilledSlotItem(1);
	}

private:
	int32 CountFilledSlots() const
	{
		int32 Count = 0;
		const int32 Num = GetSlots().Num();
		for (int32 i = 0; i < Num; ++i)
		{
			Count += GetItemAtSlot(i) != nullptr ? 1 : 0;
		}
		return Count;
	}

	/** Walks from the active slot in Direction (+1/-1), wrapping, to the first filled slot that isn't the active one. */
	UInventoryItemInstance* FindFilledSlotItem(const int32 Direction) const
	{
		const int32 Num = GetSlots().Num();
		const int32 Active = GetActiveSlotIndex();
		if (Num < 2 || Active < 0)
		{
			return nullptr;
		}

		for (int32 Step = 1; Step < Num; ++Step)
		{
			const int32 Index = ((Active + Direction * Step) % Num + Num) % Num;
			if (UInventoryItemInstance* Item = GetItemAtSlot(Index))
			{
				return Item;
			}
		}
		return nullptr;
	}
};

