#pragma once
#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

namespace NodeForgePrototype
{
    int32 Execute(const FString& Mode, const FString& InputPath, const FString& ReportPath, const FString& PreviousReport = FString(), const TSharedPtr<FJsonObject>& ReportContext = nullptr);
    bool ReadInputFile(const FString& Path, FString& Text, FString& InputDigest, FString& Error);
    bool WriteJson(const TSharedRef<FJsonObject>& Object, const FString& Path);
    FString FileSha256(const FString& Path);
    FString TextSha256(const FString& Text);
    FString WorkspaceDirectory();
    // Shared finite output boundary for Import, derived copies and native checks.
    bool ValidateTargetPath(const FString& PackageName, FString& Error);
    bool ValidateNewTargetIdentity(const FString& SourceObjectPath, const FString& RequestId, const FString& Target, FString& Error);
    bool NewCopyTarget(const FString& Source, FString& Target, FString& Error, int32 MaxLeafLength = 64);
    bool ValidateTargetFilePath(const FString& Filename, FString& Error);
    FString NormalizeDirectoryPath(const FString& InDirectory);
    FString ClassifyTargetPath(const FString& BaseDirectory, const FString& AssetType, const FString& RawPath, const FString& ParentMaterialPath = FString());
    FString NextReadableRequestId(const FString& AssetPath, const FString& PreferredId = FString());
    bool IsNodeForgeGeneratedAsset(const FString& PackageName);
    bool RecordNodeForgeGeneratedAsset(const FString& PackageName, const FString& AssetType, const FString& RequestId, const FString& FileSha256);
    bool ResolveAssetObjectPathAndSha256(const FString& RawPath, const FString& DefaultDirectory, const FString& AssetClass, FString& OutObjectPath, FString& OutSha256);
}
