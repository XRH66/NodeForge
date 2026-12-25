#pragma once
#include "CoreMinimal.h"
#include "Dom/JsonObject.h"
class FNodeForgeEditorBusinessGate;
class FNodeForgeEditorControlService;

// Module-owned transport. Workers hold immutable JSON text, never a service/widget/UObject.
class FNodeForgeEditorControlChannel
{
public:
    FNodeForgeEditorControlChannel();
    ~FNodeForgeEditorControlChannel();
    bool Start(FString& Error);
    void SetBusinessGate(const TSharedRef<FNodeForgeEditorBusinessGate>& Gate);
    void Drain(FNodeForgeEditorControlService& Service);
    void Publish(const TSharedRef<FJsonObject>& State, const TSharedRef<FJsonObject>& Draft);
    bool Stop(); // Bounded; pending I/O and its storage remain owned if completion is not proved.
    void RequestStop(); // Also safe from a synchronous GT business callback; never joins there.
    bool HasStopRequest() const;
    bool IsStopped() const;
    struct FConnectedClientSnapshot
    {
        FString Id;
        FString Name;
        FString Version;
        FString ConnectedAtUtc;
        FString LastSeenUtc;
        bool bIsBusinessOwner = false;
        FString ActiveCallId;
        uint64 ConnectedSeq = 0;
    };
    struct FPresenceErrorInfo
    {
        FString Code;
        FString ObservedAtUtc;
        FString MessageZh;
        FString SourcePath;
    };
    TSharedRef<FJsonObject> PublicIdentity() const;
    TArray<TSharedPtr<FJsonValue>> ConnectedClients() const;
    TArray<FConnectedClientSnapshot> ConnectedClientSnapshots() const;
    bool HasAnyConnectedClient() const;
    bool HasConnectedClientId(const FString& ClientId) const;
    bool HasConnectedClient(const FString& Client) const;
    void DisconnectClient(const FString& Client); // Ends only matching authenticated MCP peers, never the project service.
    bool DisconnectClientById(const FString& ClientId);
    static FString MatchPresetClientId(const FString& ClientName);
    static bool MatchesClientName(const FString& ConnectedName, const FString& TargetClient);
    static FString TranslatePresenceErrorCode(const FString& Code);
    static bool ReadLatestPresenceError(const FString& UserInstallDir, FPresenceErrorInfo& OutInfo);
    bool CheckRestrictedConnection(TSharedRef<FJsonObject>& Evidence) const;
#if WITH_DEV_AUTOMATION_TESTS
    void SetBeforeDrainProbeForChecks(TFunction<void()> Probe);
#endif
private:
    friend class FNodeForgeCallCapacityTest;
    friend class FNodeForgeAutoCallCapacityTest;
    struct FImpl;
    TUniquePtr<FImpl> Impl;
};
