#pragma once
#include "CoreMinimal.h"

// UI preferences only. Graph fields, source proofs and transport credentials stay
// in their existing shared modules, never in this project-local preferences file.
struct FNodeForgeClientDefinition
{
    FString Id, Name, Description, IconPath;
    bool bAiSelfReported = false;
    TArray<uint8> PendingIconPng; // Draft only; persisted in project Settings on Apply.
};
struct FNodeForgeObservedClient
{
    FString Id, Name, Version;
    uint64 ConnectedSeq = 0;
};
struct FNodeForgePanelPreferences
{
    FString Directory = TEXT("/Game/NodeForge");
    FString Client = TEXT("codex");
    TArray<FNodeForgeClientDefinition> CustomClients;
    bool Load(FString& Error);
    bool Save(FString& Error);
    bool Validate(FString& Error) const;
    bool Equals(const FNodeForgePanelPreferences& Other) const;
    TArray<FNodeForgeClientDefinition> Clients() const;
    FString ResolveClientIdForName(const FString& RawName) const;
    bool EnsureAiSelfReportedClient(const FString& RawName, const FString& RawVersion, FString& OutClientId, bool& bOutAdded, FString& OutError);
    bool UpdateCustomClient(const FString& ClientId, const FString& NewName, const FString& NewDescription, const TArray<uint8>& NewPendingIconPng, bool bReplaceIcon, FString& OutError);
    bool RemoveCustomClient(const FString& ClientId, FString& OutError);
    static bool DecodeIcon(const TArray<uint8>& Bytes, TArray<uint8>& Png, FString& Error);
};
class FNodeForgeClientSelectionSync
{
public:
    void LockManualSelection(const FString& ClientId);
    void UnlockManualSelection();
    bool IsManuallyLocked() const { return bManualSelectionLocked; }
    const FString& LockedClientId() const { return LockedTargetId; }
    bool HasObservedStateChanged(const TArray<FNodeForgeObservedClient>& Observed) const;
    bool ApplyObservedClients(const TArray<FNodeForgeObservedClient>& Observed, FNodeForgePanelPreferences& InOutPreferences, bool& bOutChanged, FString& OutNotice);
private:
    bool bManualSelectionLocked = false;
    FString LockedTargetId;
    uint64 LastHandledConnectSeq = 0;
    FString LastLimitWarningName;
    TMap<FString, FNodeForgeObservedClient> PreviousObserved;
};
