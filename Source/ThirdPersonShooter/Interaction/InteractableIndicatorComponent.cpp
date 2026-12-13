// Copyright Epic Games, Inc. All Rights Reserved.

#include "InteractableIndicatorComponent.h"

#include "Blueprint/UserWidget.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/CollisionProfile.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Interaction/IInteractableTarget.h"
#include "Interaction/InteractionOption.h"
#include "Interaction/InteractionQuery.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(InteractableIndicatorComponent)

UInteractableIndicatorComponent::UInteractableIndicatorComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	Space = EWidgetSpace::Screen;
	bDrawAtDesiredSize = true;
	// Centered on the actor's origin
	Pivot = FVector2D(0.5f, 0.5f);
	SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	SetGenerateOverlapEvents(false);
	CanCharacterStepUpOn = ECB_No;
	SetCastShadow(false);
}

void UInteractableIndicatorComponent::BeginPlay()
{
	// In Automatic mode UWidgetComponent stops ticking once its widget is collapsed, which would stop the range
	// check that brings it back. Keep ticking regardless of visibility.
	SetTickMode(ETickMode::Enabled);

	Super::BeginPlay();

	// Start hidden; the first tick decides whether the viewer is in range
	bInRange = true;
	ApplyInRange(false);
}

void UInteractableIndicatorComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	FVector ViewerLocation;
	const bool bNewInRange = GetViewerLocation(ViewerLocation)
		&& FVector::DistSquared(ViewerLocation, GetComponentLocation()) <= FMath::Square(MaxVisibleDistance);

	ApplyInRange(bNewInRange);

	// Only worth checking while the indicator can be seen
	if (bInRange)
	{
		TimeUntilBlockedCheck -= DeltaTime;
		if (TimeUntilBlockedCheck <= 0.f)
		{
			TimeUntilBlockedCheck = BlockedCheckInterval;
			ApplyBlocked(QueryBlocked());
		}
	}
}

const APlayerController* UInteractableIndicatorComponent::GetViewerController() const
{
	const ULocalPlayer* LocalPlayer = GetOwnerPlayer();
	return LocalPlayer ? LocalPlayer->GetPlayerController(GetWorld()) : nullptr;
}

bool UInteractableIndicatorComponent::GetViewerLocation(FVector& OutLocation) const
{
	const APlayerController* PC = GetViewerController();
	if (!PC)
	{
		return false;
	}

	if (const APawn* Pawn = PC->GetPawn())
	{
		OutLocation = Pawn->GetActorLocation();
		return true;
	}

	if (PC->PlayerCameraManager)
	{
		OutLocation = PC->PlayerCameraManager->GetCameraLocation();
		return true;
	}

	return false;
}

bool UInteractableIndicatorComponent::QueryBlocked() const
{
	AActor* Owner = GetOwner();
	IInteractableTarget* Target = Cast<IInteractableTarget>(Owner);
	const APlayerController* PC = GetViewerController();
	if (!Target || !PC)
	{
		return false;
	}

	// Same query the interaction scan builds, so the indicator agrees with the prompt
	FInteractionQuery Query;
	Query.RequestingAvatar = PC->GetPawn();
	Query.RequestingController = const_cast<APlayerController*>(PC);

	TArray<FInteractionOption> Options;
	FInteractionOptionBuilder Builder(TScriptInterface<IInteractableTarget>(Owner), Options);
	Target->GatherInteractionOptions(Query, Builder);

	if (Options.IsEmpty())
	{
		return false;
	}

	for (const FInteractionOption& Option : Options)
	{
		if (!Option.bBlocked)
		{
			return false;
		}
	}
	return true;
}

void UInteractableIndicatorComponent::ApplyInRange(bool bNewInRange)
{
	UUserWidget* UserWidget = GetUserWidgetObject();
	if (bNewInRange == bInRange || !UserWidget)
	{
		return;
	}

	bInRange = bNewInRange;
	UserWidget->SetVisibility(bInRange ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);

	// Re-check right away when coming back into range, so a stale state doesn't flash
	TimeUntilBlockedCheck = 0.f;
}

void UInteractableIndicatorComponent::ApplyBlocked(bool bNewBlocked)
{
	UUserWidget* UserWidget = GetUserWidgetObject();
	if (bNewBlocked == bBlocked || !UserWidget)
	{
		return;
	}

	bBlocked = bNewBlocked;
	UserWidget->SetRenderOpacity(bBlocked ? BlockedOpacity : 1.f);
}
