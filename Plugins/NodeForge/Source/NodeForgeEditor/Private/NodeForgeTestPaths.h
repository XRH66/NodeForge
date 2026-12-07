#pragma once

#include "CoreMinimal.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "NodeForgeInstallation.h"
#include "Serialization/JsonSerializer.h"

namespace NodeForgeTestPaths
{
namespace Detail
{
inline bool Canonicalize(const FString& Input, FString& OutPath, FString& OutError)
{
    OutPath.Empty();
    OutError.Empty();
    if (Input.IsEmpty())
    {
        OutError = TEXT("Path is empty.");
        return false;
    }

    FString SlashNormalized = Input;
    SlashNormalized.ReplaceInline(TEXT("\\"), TEXT("/"));
    TArray<FString> Parts;
    SlashNormalized.ParseIntoArray(Parts, TEXT("/"), false);
    if (Parts.Contains(TEXT("..")))
    {
        OutError = TEXT("Path contains a parent traversal segment.");
        return false;
    }

    OutPath = FPaths::ConvertRelativePathToFull(Input);
    FPaths::NormalizeFilename(OutPath);
    if (!FPaths::CollapseRelativeDirectories(OutPath))
    {
        OutError = TEXT("Path could not be canonicalized.");
        OutPath.Empty();
        return false;
    }
    return true;
}
}

inline bool TestRoot(const FString& TestName, FString& OutRoot, FString& OutError)
{
    OutRoot.Empty();
    OutError.Empty();
    if (TestName.IsEmpty() || TestName == TEXT(".") || TestName == TEXT("..")
        || TestName.Contains(TEXT("/")) || TestName.Contains(TEXT("\\")))
    {
        OutError = TEXT("Test name must be one non-empty path segment.");
        return false;
    }

    const FString StateRoot = NodeForgeInstallation::StateDirectory();
    if (StateRoot.IsEmpty())
    {
        OutError = TEXT("NodeForge installation state directory is unavailable.");
        return false;
    }
    return Detail::Canonicalize(StateRoot / TEXT("Reports/InstalledOnly") / TestName, OutRoot, OutError);
}

inline bool IsUnder(const FString& Path, const FString& Root)
{
    FString CanonicalPath, CanonicalRoot, Error;
    if (!Detail::Canonicalize(Path, CanonicalPath, Error)
        || !Detail::Canonicalize(Root, CanonicalRoot, Error))
        return false;

    FPaths::NormalizeDirectoryName(CanonicalPath);
    FPaths::NormalizeDirectoryName(CanonicalRoot);
    return !CanonicalRoot.IsEmpty()
        && !CanonicalPath.Equals(CanonicalRoot, ESearchCase::IgnoreCase)
        && CanonicalPath.StartsWith(CanonicalRoot + TEXT("/"), ESearchCase::IgnoreCase);
}

inline bool RequireProjectPathEndsWith(const TArray<FString>& ExpectedComponents, FString& OutError)
{
    OutError.Empty();
    if (ExpectedComponents.IsEmpty())
    {
        OutError = TEXT("Expected project path components are empty.");
        return false;
    }

    FString Project;
    if (!Detail::Canonicalize(FPaths::ConvertRelativePathToFull(FPaths::GetProjectFilePath()), Project, OutError))
        return false;

    FString Current = Project;
    for (int32 Index = ExpectedComponents.Num() - 1; Index >= 0; --Index)
    {
        if (!FPaths::GetCleanFilename(Current).Equals(ExpectedComponents[Index], ESearchCase::CaseSensitive))
        {
            FString Expected;
            for (const FString& Component : ExpectedComponents)
            {
                if (!Expected.IsEmpty())
                    Expected += TEXT("/");
                Expected += Component;
            }
            OutError = TEXT("Project path must end with ") + Expected + TEXT(".");
            return false;
        }
        if (Index > 0)
            Current = FPaths::GetPath(Current);
    }
    return true;
}

inline bool RequireIsolatedProject(FString& OutError)
{
    OutError.Empty();
    FString Project;
    const FString CurrentProject = FPaths::ConvertRelativePathToFull(FPaths::GetProjectFilePath());
    if (!Detail::Canonicalize(CurrentProject, Project, OutError))
    {
        OutError = TEXT("Current project path is invalid: ") + OutError;
        return false;
    }

    const FString ProjectName = FPaths::GetBaseFilename(Project);
    const FString ProjectDirectory = FPaths::GetPath(Project);
    const FString RunsDirectory = FPaths::GetPath(ProjectDirectory);
    const FString ValidationDirectory = FPaths::GetPath(RunsDirectory);
    if (!FPaths::GetExtension(Project).Equals(TEXT("uproject"), ESearchCase::IgnoreCase)
        || ProjectName.IsEmpty()
        || !FPaths::GetCleanFilename(ProjectDirectory).Equals(ProjectName, ESearchCase::IgnoreCase)
        || !FPaths::GetCleanFilename(RunsDirectory).Equals(TEXT("RegressionRuns"), ESearchCase::CaseSensitive)
        || !FPaths::GetCleanFilename(ValidationDirectory).Equals(TEXT("ValidationProject"), ESearchCase::CaseSensitive))
    {
        OutError = TEXT("Isolated project must be ValidationProject/RegressionRuns/<Name>/<Name>.uproject.");
        return false;
    }

    const FString StateRoot = NodeForgeInstallation::StateDirectory();
    if (StateRoot.IsEmpty())
    {
        OutError = TEXT("NodeForge installation state directory is unavailable.");
        return false;
    }
    const FString MarkerPath = StateRoot / TEXT("Reports/InstalledOnly/IsolatedProject.json");
    if (!IFileManager::Get().FileExists(*MarkerPath))
    {
        OutError = TEXT("Isolated project marker is missing: ") + MarkerPath;
        return false;
    }

    FString Json;
    TSharedPtr<FJsonObject> Marker;
    FString MarkerProject, MarkerProjectName, MarkerFormat;
    if (!FFileHelper::LoadFileToString(Json, *MarkerPath)
        || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Marker)
        || !Marker.IsValid()
        || !Marker->TryGetStringField(TEXT("format"), MarkerFormat)
        || MarkerFormat != TEXT("NodeForgeIsolatedProject1")
        || !Marker->TryGetStringField(TEXT("project"), MarkerProject)
        || !Marker->TryGetStringField(TEXT("projectName"), MarkerProjectName))
    {
        OutError = TEXT("Isolated project marker is invalid: ") + MarkerPath;
        return false;
    }

    FString CanonicalMarkerProject;
    if (!Detail::Canonicalize(FPaths::ConvertRelativePathToFull(MarkerProject), CanonicalMarkerProject, OutError)
        || !FPaths::IsSamePath(CanonicalMarkerProject, Project)
        || MarkerProjectName != ProjectName)
    {
        OutError = TEXT("Isolated project marker does not match the current project.");
        return false;
    }
    return true;
}
}
