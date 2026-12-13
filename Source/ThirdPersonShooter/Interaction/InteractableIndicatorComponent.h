// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "Components/WidgetComponent.h"

#include "InteractableIndicatorComponent.generated.h"

class APlayerController;

/**
 * UInteractableIndicatorComponent
 *
 * A screen-space widget that hovers over a world interactable and is only shown while the local player's pawn
 * (or camera, when there is no pawn) is within MaxVisibleDistance of it. While shown, it is dimmed to BlockedOpacity
 * when every interaction option the owner offers the local player is blocked (e.g. a pickup with a full inventory).
 */
UCLASS(ClassGroup = (Interaction), meta = (BlueprintSpawnableComponent))
class THIRDPERSONSHOOTER_API UInteractableIndicatorComponent : public UWidgetComponent
{
	GENERATED_BODY()

public:

	UInteractableIndicatorComponent(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	/** True while the viewer is close enough for the indicator to be shown. */
	UFUNCTION(BlueprintPure, Category = "Indicator")
	bool IsInRange() const { return bInRange; }

	/** True while the owner can't currently be interacted with by the local player. */
	UFUNCTION(BlueprintPure, Category = "Indicator")
	bool IsBlocked() const { return bBlocked; }

protected:

	/** The indicator is hidden while the viewer is farther than this from it, in cm (1000 = 10m). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Indicator", meta = (ClampMin = "0", Units = "cm"))
	float MaxVisibleDistance = 1000.f;

	/** Render opacity of the widget while the owner's interaction options are all blocked. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Indicator", meta = (ClampMin = "0", ClampMax = "1"))
	float BlockedOpacity = 0.5f;

	/** How often, in seconds, to re-check whether the owner is blocked while the indicator is shown. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Indicator", meta = (ClampMin = "0", Units = "s"))
	float BlockedCheckInterval = 0.5f;

private:

	const APlayerController* GetViewerController() const;

	/** Where distance is measured from: the local player's pawn, or its camera when it has no pawn. */
	bool GetViewerLocation(FVector& OutLocation) const;

	/** Asks the owner's IInteractableTarget for the local player's options; blocked only if all of them are. */
	bool QueryBlocked() const;

	void ApplyInRange(bool bNewInRange);
	void ApplyBlocked(bool bNewBlocked);

	bool bInRange = false;
	bool bBlocked = false;
	float TimeUntilBlockedCheck = 0.f;
};
