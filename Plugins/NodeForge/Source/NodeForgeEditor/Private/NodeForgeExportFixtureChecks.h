// Project-owned test-only guards, shared by the two saved export fixture tests.
#pragma once
#include "CoreMinimal.h"
#include "NodeForgeTestPaths.h"
#include "HAL/FileManager.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "UObject/Package.h"

namespace NodeForgeExportFixtureChecks
{
inline bool TestRootForReport(const FString& ReportPath,FString& OutRoot,FString& Error)
{
    OutRoot.Empty();
    Error.Empty();
    FString Report,InstalledRoot;
    const FString StateRoot=NodeForgeInstallation::StateDirectory();
    if(StateRoot.IsEmpty())
    {Error=TEXT("NodeForge installation state directory is unavailable.");return false;}
    if(!NodeForgeTestPaths::Detail::Canonicalize(ReportPath,Report,Error)
        || !NodeForgeTestPaths::Detail::Canonicalize(StateRoot/TEXT("Reports/InstalledOnly"),InstalledRoot,Error))
        return false;
    if(!NodeForgeTestPaths::IsUnder(Report,InstalledRoot))
    {Error=TEXT("Export fixture report must be below Reports/InstalledOnly.");return false;}

    FString Relative=Report.Mid(InstalledRoot.Len());
    Relative.RemoveFromStart(TEXT("/"));
    TArray<FString> Parts;
    Relative.ParseIntoArray(Parts,TEXT("/"),true);
    if(Parts.Num()<3 || Parts[1]!=TEXT("Runs"))
    {Error=TEXT("Export fixture report must be below <TestRoot>/Runs.");return false;}
    if(!NodeForgeTestPaths::TestRoot(Parts[0],OutRoot,Error)
        || !NodeForgeTestPaths::IsUnder(Report,OutRoot/TEXT("Runs")))
    {Error=TEXT("Export fixture report is outside its test Run root: ")+Error;return false;}
    return true;
}

inline bool ValidateSetup(const FString& ReportPath,const TArray<const TCHAR*>& Names,
    const FString& Prefix,FString& Error)
{
    FString Root,Report;
    if(!NodeForgeTestPaths::RequireIsolatedProject(Error))
        return false;
    if(!TestRootForReport(ReportPath,Root,Error))
        return false;
    if(!NodeForgeTestPaths::Detail::Canonicalize(ReportPath,Report,Error)
        || !NodeForgeTestPaths::IsUnder(Report,Root/TEXT("Runs"))
        || !FPaths::GetExtension(Report).Equals(TEXT("json"),ESearchCase::CaseSensitive)
        || IFileManager::Get().FileExists(*Report) || IFileManager::Get().DirectoryExists(*Report))
    {Error=TEXT("Export fixtures require a fresh JSON report inside <TestRoot>/Runs");return false;}
    // Check every target before creating the first package; a late collision must
    // not leave the earlier fixtures saved without a terminal report.
    for(const TCHAR* Name:Names)
    {
        const FString Target=TEXT("/Game/NodeForgeTests/")+Prefix+Name;
        const FString File=FPackageName::LongPackageNameToFilename(Target,FPackageName::GetAssetPackageExtension());
        if(FPackageName::DoesPackageExist(Target) || FindPackage(nullptr,*Target)
            || IFileManager::Get().FileExists(*File))
        {Error=TEXT("Export fixture target collision: ")+Target;return false;}
    }
    return true;
}
}
