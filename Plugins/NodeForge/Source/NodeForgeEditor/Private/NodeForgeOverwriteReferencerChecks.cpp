// Project-owned regression for in-place Blueprint overwrite references.
#include "NodeForgePrototype.h"
#include "NodeForgeInstallation.h"
#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
#include "AssetRegistry/AssetRegistryModule.h"
#include "EdGraph/EdGraph.h"
#include "Editor.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "FileHelpers.h"
#include "GameFramework/Actor.h"
#include "HAL/CriticalSection.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "K2Node_CallParentFunction.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/CompilerResultsLog.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Logging/LogMacros.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/OutputDevice.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UnrealType.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FNodeForgeOverwriteReferencersTest,
    "NodeForge.OverwriteReferencers",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

namespace NodeForgeOverwriteReferencerChecksPrivate
{
const TCHAR* TargetInstanceTag = TEXT("NodeForgeOverwriteTargetInstance");
const TCHAR* ChildInstanceTag = TEXT("NodeForgeOverwriteChildInstance");

class FEnsureCapture final : public FOutputDevice
{
public:
    virtual void Serialize(
        const TCHAR* Value,
        ELogVerbosity::Type Verbosity,
        const FName& Category) override
    {
        const FString Message(Value);
        if (Message.Contains(TEXT("Ensure condition failed"), ESearchCase::CaseSensitive))
        {
            FScopeLock ScopeLock(&Lock);
            Matches.Add(Message.TrimEnd());
        }
    }

    TArray<FString> Lines() const
    {
        FScopeLock ScopeLock(&Lock);
        return Matches;
    }

private:
    mutable FCriticalSection Lock;
    TArray<FString> Matches;
};

TSharedPtr<FJsonObject> ReadJson(const FString& Path)
{
    FString Text;
    TSharedPtr<FJsonObject> Json;
    if (FFileHelper::LoadFileToString(Text, *Path))
        FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Json);
    return Json;
}

FString ObjectPath(const FString& PackageName)
{
    return PackageName + TEXT(".") + FPackageName::GetShortName(PackageName);
}

FString AssetFilename(
    const FString& PackageName,
    FString Extension = FString())
{
    if (Extension.IsEmpty())
        Extension = FPackageName::GetAssetPackageExtension();
    return FPaths::ConvertRelativePathToFull(
        FPackageName::LongPackageNameToFilename(PackageName, Extension));
}

bool PackageExists(const FString& PackageName)
{
    return FPackageName::DoesPackageExist(PackageName)
        || FindPackage(nullptr, *PackageName) != nullptr;
}

TSharedPtr<FJsonObject> BlueprintDocument(
    const FString& CatalogDigest,
    const FString& AssetPath,
    const FString& RequestId,
    const TCHAR* PrintText,
    bool bAddLayoutVariables)
{
    auto Root = MakeShared<FJsonObject>();
    Root->SetStringField(TEXT("format"), TEXT("NodeForgeGraph"));
    Root->SetNumberField(TEXT("version"), 2);
    Root->SetStringField(TEXT("requestId"), RequestId);
    Root->SetStringField(TEXT("assetType"), TEXT("Blueprint"));
    Root->SetStringField(TEXT("assetPath"), AssetPath);
    Root->SetStringField(TEXT("catalogDigest"), CatalogDigest);

    auto Settings = MakeShared<FJsonObject>();
    Settings->SetStringField(TEXT("parentClass"), TEXT("/Script/Engine.Actor"));
    TArray<TSharedPtr<FJsonValue>> Variables;
    if (bAddLayoutVariables)
    {
        auto Count = MakeShared<FJsonObject>();
        Count->SetStringField(TEXT("name"), TEXT("OvrAddedCount"));
        Count->SetStringField(TEXT("type"), TEXT("int"));
        Count->SetField(TEXT("default"), MakeShared<FJsonValueNumber>(7));
        Variables.Add(MakeShared<FJsonValueObject>(Count));

        auto Label = MakeShared<FJsonObject>();
        Label->SetStringField(TEXT("name"), TEXT("OvrAddedLabel"));
        Label->SetStringField(TEXT("type"), TEXT("string"));
        Label->SetField(
            TEXT("default"),
            MakeShared<FJsonValueString>(TEXT("layout changed by v02")));
        Variables.Add(MakeShared<FJsonValueObject>(Label));
    }
    Settings->SetArrayField(TEXT("variables"), Variables);
    Root->SetObjectField(TEXT("settings"), Settings);

    auto Begin = MakeShared<FJsonObject>();
    Begin->SetStringField(TEXT("id"), TEXT("Begin"));
    Begin->SetStringField(TEXT("class"), TEXT("/Script/BlueprintGraph.K2Node_Event"));
    auto BeginProperties = MakeShared<FJsonObject>();
    BeginProperties->SetStringField(TEXT("owner"), TEXT("/Script/Engine.Actor"));
    BeginProperties->SetStringField(TEXT("member"), TEXT("ReceiveBeginPlay"));
    Begin->SetObjectField(TEXT("properties"), BeginProperties);

    auto Print = MakeShared<FJsonObject>();
    Print->SetStringField(TEXT("id"), TEXT("Print"));
    Print->SetStringField(
        TEXT("class"),
        TEXT("/Script/BlueprintGraph.K2Node_CallFunction"));
    auto PrintProperties = MakeShared<FJsonObject>();
    PrintProperties->SetStringField(
        TEXT("owner"),
        TEXT("/Script/Engine.KismetSystemLibrary"));
    PrintProperties->SetStringField(TEXT("member"), TEXT("PrintString"));
    Print->SetObjectField(TEXT("properties"), PrintProperties);
    auto PrintDefaults = MakeShared<FJsonObject>();
    PrintDefaults->SetStringField(TEXT("InString"), PrintText);
    PrintDefaults->SetBoolField(TEXT("bPrintToScreen"), false);
    PrintDefaults->SetBoolField(TEXT("bPrintToLog"), true);
    Print->SetObjectField(TEXT("defaults"), PrintDefaults);

    TArray<TSharedPtr<FJsonValue>> Nodes;
    Nodes.Add(MakeShared<FJsonValueObject>(Begin));
    Nodes.Add(MakeShared<FJsonValueObject>(Print));
    Root->SetArrayField(TEXT("nodes"), Nodes);

    auto Edge = MakeShared<FJsonObject>();
    Edge->SetStringField(TEXT("from"), TEXT("Begin"));
    Edge->SetStringField(TEXT("output"), TEXT("then"));
    Edge->SetStringField(TEXT("to"), TEXT("Print"));
    Edge->SetStringField(TEXT("input"), TEXT("execute"));
    Root->SetArrayField(
        TEXT("edges"),
        {MakeShared<FJsonValueObject>(Edge)});
    return Root;
}

bool SaveAsset(UObject* Asset, FString& OutFilename, FString& Error)
{
    if (!Asset)
    {
        Error = TEXT("asset is null");
        return false;
    }
    UPackage* Package = Asset->GetOutermost();
    if (!Package)
    {
        Error = TEXT("asset has no package");
        return false;
    }
    OutFilename = AssetFilename(Package->GetName());
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(OutFilename), true);
    Package->MarkPackageDirty();
    FAssetRegistryModule::AssetCreated(Asset);
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    Args.SaveFlags = SAVE_None;
    Args.bWarnOfLongFilename = false;
    if (!UPackage::SavePackage(Package, Asset, *OutFilename, Args))
    {
        Error = FString::Printf(
            TEXT("SavePackage failed for %s"),
            *Package->GetName());
        return false;
    }
    return true;
}

TArray<FString> JsonStringArray(const TArray<TSharedPtr<FJsonValue>>& Values)
{
    TArray<FString> Strings;
    for (const TSharedPtr<FJsonValue>& Value : Values)
    {
        FString String;
        if (Value && Value->TryGetString(String))
            Strings.Add(String);
    }
    return Strings;
}

TArray<AActor*> FindTaggedActors(UWorld* World, FName Tag)
{
    TArray<AActor*> Matches;
    if (!World)
        return Matches;
    for (TActorIterator<AActor> It(World); It; ++It)
    {
        if (It->ActorHasTag(Tag))
            Matches.Add(*It);
    }
    return Matches;
}

FString ActorPaths(const TArray<AActor*>& Actors)
{
    TArray<FString> Paths;
    for (AActor* Actor : Actors)
        Paths.Add(Actor ? Actor->GetPathName() : TEXT("null"));
    return FString::Join(Paths, TEXT(","));
}

bool FindRecompiledDependent(
    const TSharedPtr<FJsonObject>& Overwrite,
    const FString& ChildPath,
    FString& OutStatus,
    int32& OutErrors,
    int32& OutWarnings)
{
    const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
    if (!Overwrite
        || !Overwrite->TryGetArrayField(TEXT("recompiledDependents"), Values)
        || !Values)
    {
        return false;
    }
    for (const TSharedPtr<FJsonValue>& Value : *Values)
    {
        const TSharedPtr<FJsonObject>* Object = nullptr;
        if (!Value || !Value->TryGetObject(Object) || !Object || !*Object)
            continue;
        FString Blueprint;
        if (!(*Object)->TryGetStringField(TEXT("blueprint"), Blueprint)
            || Blueprint != ChildPath)
        {
            continue;
        }
        (*Object)->TryGetStringField(TEXT("status"), OutStatus);
        (*Object)->TryGetNumberField(TEXT("errors"), OutErrors);
        (*Object)->TryGetNumberField(TEXT("warnings"), OutWarnings);
        return true;
    }
    return false;
}
}

bool FNodeForgeOverwriteReferencersTest::RunTest(const FString& Parameters)
{
    using namespace NodeForgeOverwriteReferencerChecksPrivate;
    FString Output;
    const FString Workspace = NodeForgePrototype::WorkspaceDirectory();
    const FString ReportsRoot =
        FPaths::ConvertRelativePathToFull(Workspace / TEXT("Reports"));
    if (!FParse::Value(
            FCommandLine::Get(),
            TEXT("NFOverwriteRefReport="),
            Output)
        || Workspace.IsEmpty()
        || IFileManager::Get().FileExists(*Output)
        || !FPaths::IsUnderDirectory(
            FPaths::ConvertRelativePathToFull(Output),
            ReportsRoot))
    {
        AddError(TEXT("Use a fresh NFOverwriteRefReport in workspace Reports."));
        return false;
    }

    FString Tag;
    for (TCHAR Character : FPaths::GetBaseFilename(Output))
    {
        if (FChar::IsAlnum(Character))
            Tag.AppendChar(Character);
    }
    if (Tag.IsEmpty())
    {
        AddError(TEXT("Report filename must contain letters or digits for a unique tag."));
        return false;
    }

    const FString Work =
        FPaths::GetPath(Output)
        / (FPaths::GetBaseFilename(Output) + TEXT("Evidence"));
    TArray<TSharedPtr<FJsonValue>> Rows;
    auto Result = MakeShared<FJsonObject>();
    auto Scenarios = MakeShared<FJsonObject>();
    Result->SetStringField(TEXT("test"), TEXT("NodeForge.OverwriteReferencers"));
    Result->SetStringField(TEXT("report"), FPaths::ConvertRelativePathToFull(Output));
    Result->SetStringField(TEXT("tag"), Tag);
    Result->SetStringField(TEXT("workDirectory"), Work);

    auto Record = [&](
        const FString& Name,
        bool Passed,
        const FString& Detail = FString())
    {
        if (!Passed)
            AddError(Detail.IsEmpty() ? Name : Name + TEXT(": ") + Detail);
        auto Row = MakeShared<FJsonObject>();
        Row->SetStringField(TEXT("case"), Name);
        Row->SetBoolField(TEXT("passed"), Passed);
        if (!Detail.IsEmpty())
            Row->SetStringField(TEXT("detail"), Detail);
        Rows.Add(MakeShared<FJsonValueObject>(Row));
        return Passed;
    };

    auto Finish = [&]() -> bool
    {
        Result->SetStringField(
            TEXT("status"),
            HasAnyErrors() ? TEXT("failed") : TEXT("passed"));
        Result->SetArrayField(TEXT("cases"), Rows);
        Result->SetObjectField(TEXT("scenarios"), Scenarios);
        const FString Module =
            FModuleManager::Get().GetModuleFilename(TEXT("NodeForgeEditor"));
        Result->SetStringField(TEXT("moduleFilename"), Module);
        Result->SetStringField(
            TEXT("moduleFileSha256"),
            NodeForgePrototype::FileSha256(Module));
        Result->SetNumberField(
            TEXT("pid"),
            FPlatformProcess::GetCurrentProcessId());
        const FString EvidencePath = Work / TEXT("Summary.json");
        Result->SetStringField(TEXT("evidenceReport"), EvidencePath);
        const bool EvidenceWritten =
            NodeForgePrototype::WriteJson(Result, EvidencePath);
        const bool Written = NodeForgePrototype::WriteJson(Result, Output);
        if (!EvidenceWritten)
            AddError(TEXT("Failed to write grouped overwrite-reference evidence."));
        if (!Written)
            AddError(TEXT("Failed to write overwrite-reference evidence report."));
        return EvidenceWritten && Written && !HasAnyErrors();
    };

    FString CatalogDigest;
    FString Error;
    if (!Record(
            TEXT("CurrentCatalogIdentity"),
            NodeForgeInstallation::CatalogIdentity(CatalogDigest, Error)
                && CatalogDigest.Len() == 64,
            Error))
    {
        return Finish();
    }
    Result->SetStringField(TEXT("catalogDigest"), CatalogDigest);

    const FString TagA = Tag + TEXT("A");
    const FString TagB = Tag + TEXT("B");
    auto PathsFor = [](const FString& ScenarioTag)
    {
        TSharedPtr<FJsonObject> Paths = MakeShared<FJsonObject>();
        Paths->SetStringField(
            TEXT("targetPackage"),
            FString::Printf(
                TEXT("/Game/NodeForge/Blueprints/BP_OvrTarget%s/BP_OvrTarget%s"),
                *ScenarioTag,
                *ScenarioTag));
        Paths->SetStringField(
            TEXT("childPackage"),
            FString::Printf(
                TEXT("/Game/NodeForge/Blueprints/BP_OvrChild%s/BP_OvrChild%s"),
                *ScenarioTag,
                *ScenarioTag));
        Paths->SetStringField(
            TEXT("mapPackage"),
            FString::Printf(
                TEXT("/Game/NodeForge/Maps/L_OvrRefs%s"),
                *ScenarioTag));
        return Paths;
    };

    const TSharedPtr<FJsonObject> PathsA = PathsFor(TagA);
    const TSharedPtr<FJsonObject> PathsB = PathsFor(TagB);
    TArray<FString> FreshDetails;
    bool bFresh = true;
    for (const TSharedPtr<FJsonObject>& Paths : {PathsA, PathsB})
    {
        for (const TCHAR* Field :
            {TEXT("targetPackage"), TEXT("childPackage"), TEXT("mapPackage")})
        {
            const FString Package = Paths->GetStringField(Field);
            const bool Exists = PackageExists(Package);
            bFresh &= !Exists;
            FreshDetails.Add(
                FString::Printf(TEXT("%s=%d"), *Package, Exists));
        }
    }
    if (!Record(
            TEXT("FreshScenarioPaths"),
            bFresh,
            FString::Join(FreshDetails, TEXT("; "))))
    {
        return Finish();
    }

    auto RunScenario = [&](
        const TCHAR* ScenarioName,
        const FString& ScenarioTag,
        bool bChangeLayout) -> bool
    {
        const TSharedPtr<FJsonObject> Paths =
            bChangeLayout ? PathsB : PathsA;
        const FString TargetPackage =
            Paths->GetStringField(TEXT("targetPackage"));
        const FString ChildPackage =
            Paths->GetStringField(TEXT("childPackage"));
        const FString MapPackage =
            Paths->GetStringField(TEXT("mapPackage"));
        const FString TargetName = FPackageName::GetShortName(TargetPackage);
        const FString ChildName = FPackageName::GetShortName(ChildPackage);
        const FString Prefix = FString(ScenarioName) + TEXT(".");
        const FString ScenarioRoot =
            Work / FString(ScenarioName);

        auto Scenario = MakeShared<FJsonObject>();
        Scenario->SetStringField(TEXT("tag"), ScenarioTag);
        Scenario->SetObjectField(TEXT("paths"), Paths);
        Scenario->SetBoolField(TEXT("layoutChanged"), bChangeLayout);
        Scenarios->SetObjectField(ScenarioName, Scenario);

        const FString V1Input =
            ScenarioRoot / (TargetName + TEXT("_v01.json"));
        const FString V1ReportPath =
            ScenarioRoot / (TargetName + TEXT("_v01.report.json"));
        const FString V2Input =
            ScenarioRoot / (TargetName + TEXT("_v02.json"));
        const FString V2ReportPath =
            ScenarioRoot / (TargetName + TEXT("_v02.report.json"));
        Scenario->SetStringField(TEXT("v01ReportPath"), V1ReportPath);
        Scenario->SetStringField(TEXT("v02ReportPath"), V2ReportPath);

        const auto V1Document = BlueprintDocument(
            CatalogDigest,
            TargetPackage,
            TargetName + TEXT("_v01"),
            TEXT("NodeForge overwrite reference v01"),
            false);
        if (!Record(
                Prefix + TEXT("V01InputSaved"),
                NodeForgePrototype::WriteJson(V1Document.ToSharedRef(), V1Input)))
        {
            return false;
        }
        const int32 V1Code =
            NodeForgePrototype::Execute(TEXT("Import"), V1Input, V1ReportPath);
        const auto V1Report = ReadJson(V1ReportPath);
        FString V1Status;
        if (V1Report)
            V1Report->TryGetStringField(TEXT("overallStatus"), V1Status);
        if (V1Report)
            Scenario->SetObjectField(TEXT("v01Report"), V1Report);
        if (!Record(
                Prefix + TEXT("V01ImportWaitingPersistence"),
                V1Code == 0 && V1Status == TEXT("waitingPersistence"),
                FString::Printf(
                    TEXT("code=%d status=%s"),
                    V1Code,
                    *V1Status)))
        {
            return false;
        }

        UBlueprint* Target =
            LoadObject<UBlueprint>(nullptr, *ObjectPath(TargetPackage));
        if (!Record(
                Prefix + TEXT("V01TargetBlueprintLoaded"),
                Target && Target->GeneratedClass,
                FString::Printf(
                    TEXT("target=%s generatedClass=%s"),
                    Target ? *Target->GetPathName() : TEXT("null"),
                    Target && Target->GeneratedClass
                        ? *Target->GeneratedClass->GetPathName()
                        : TEXT("null"))))
        {
            return false;
        }

        UPackage* ChildOuter = CreatePackage(*ChildPackage);
        UBlueprint* Child = FKismetEditorUtilities::CreateBlueprint(
            Target->GeneratedClass,
            ChildOuter,
            FName(*ChildName),
            BPTYPE_Normal,
            UBlueprint::StaticClass(),
            UBlueprintGeneratedClass::StaticClass(),
            FName(TEXT("NodeForgeOverwriteReferencerChecks")));
        bool bChildCreated =
            Child && Child->ParentClass == Target->GeneratedClass;
        if (!Record(
                Prefix + TEXT("ChildBlueprintCreated"),
                bChildCreated,
                FString::Printf(
                    TEXT("child=%s parent=%s"),
                    Child ? *Child->GetPathName() : TEXT("null"),
                    Child && Child->ParentClass
                        ? *Child->ParentClass->GetPathName()
                        : TEXT("null"))))
        {
            return false;
        }

        UEdGraph* EventGraph =
            FBlueprintEditorUtils::FindEventGraph(Child);
        TArray<UK2Node_CallParentFunction*> ParentCalls;
        if (EventGraph)
            EventGraph->GetNodesOfClass(ParentCalls);
        if (!Record(
                Prefix + TEXT("ChildEventGraphCallsParent"),
                EventGraph && ParentCalls.Num() > 0,
                FString::Printf(
                    TEXT("eventGraph=%s parentCalls=%d"),
                    EventGraph ? *EventGraph->GetPathName() : TEXT("null"),
                    ParentCalls.Num())))
        {
            return false;
        }

        FCompilerResultsLog ChildCompile;
        ChildCompile.SetSourcePath(Child->GetPathName());
        FKismetEditorUtilities::CompileBlueprint(
            Child,
            EBlueprintCompileOptions::None,
            &ChildCompile);
        FString ChildFilename;
        const bool ChildSaved = SaveAsset(Child, ChildFilename, Error);
        if (!Record(
                Prefix + TEXT("ChildBlueprintCompiledAndSaved"),
                ChildCompile.NumErrors == 0 && ChildSaved,
                FString::Printf(
                    TEXT("errors=%d saved=%d file=%s error=%s"),
                    ChildCompile.NumErrors,
                    ChildSaved,
                    *ChildFilename,
                    *Error)))
        {
            return false;
        }

        UWorld* World = GEditor ? GEditor->NewMap() : nullptr;
        AActor* TargetActor =
            World && Target->GeneratedClass
                ? World->SpawnActor<AActor>(
                      Target->GeneratedClass,
                      FVector::ZeroVector,
                      FRotator::ZeroRotator)
                : nullptr;
        AActor* ChildActor =
            World && Child->GeneratedClass
                ? World->SpawnActor<AActor>(
                      Child->GeneratedClass,
                      FVector::ZeroVector,
                      FRotator::ZeroRotator)
                : nullptr;
        if (TargetActor)
        {
            TargetActor->SetActorLabel(TargetInstanceTag);
            TargetActor->Tags.AddUnique(FName(TargetInstanceTag));
        }
        if (ChildActor)
        {
            ChildActor->SetActorLabel(ChildInstanceTag);
            ChildActor->Tags.AddUnique(FName(ChildInstanceTag));
        }
        const bool MapSaved =
            World && TargetActor && ChildActor
            && UEditorLoadingAndSavingUtils::SaveMap(World, MapPackage);
        if (!Record(
                Prefix + TEXT("LevelInstancesCreatedAndSaved"),
                MapSaved,
                FString::Printf(
                    TEXT("world=%s target=%s child=%s"),
                    World ? *World->GetPathName() : TEXT("null"),
                    TargetActor ? *TargetActor->GetPathName() : TEXT("null"),
                    ChildActor ? *ChildActor->GetPathName() : TEXT("null"))))
        {
            return false;
        }

        UClass* OldGeneratedClass = Target->GeneratedClass;
        const FString OldGeneratedClassPath =
            OldGeneratedClass ? OldGeneratedClass->GetPathName() : FString();
        const FString OriginalTargetActorPath =
            TargetActor->GetPathName();
        const FString OriginalChildActorPath =
            ChildActor->GetPathName();
        Scenario->SetStringField(
            TEXT("oldGeneratedClass"),
            OldGeneratedClassPath);
        Scenario->SetStringField(
            TEXT("originalTargetActor"),
            OriginalTargetActorPath);
        Scenario->SetStringField(
            TEXT("originalChildActor"),
            OriginalChildActorPath);

        const auto V2Document = BlueprintDocument(
            CatalogDigest,
            TargetPackage,
            TargetName + TEXT("_v02"),
            bChangeLayout
                ? TEXT("NodeForge overwrite layout v02")
                : TEXT("NodeForge overwrite text v02"),
            bChangeLayout);
        if (!Record(
                Prefix + TEXT("V02InputSaved"),
                NodeForgePrototype::WriteJson(V2Document.ToSharedRef(), V2Input)))
        {
            return false;
        }

        FEnsureCapture EnsureCapture;
        GLog->AddOutputDevice(&EnsureCapture);
        const int32 V2Code =
            NodeForgePrototype::Execute(TEXT("Import"), V2Input, V2ReportPath);
        const auto V2Report = ReadJson(V2ReportPath);
        FString V2Status;
        if (V2Report)
            V2Report->TryGetStringField(TEXT("overallStatus"), V2Status);

        TSharedPtr<FJsonObject> Overwrite;
        if (V2Report
            && V2Report->HasTypedField<EJson::Object>(TEXT("overwrite")))
        {
            Overwrite = V2Report->GetObjectField(TEXT("overwrite"));
        }
        const TArray<TSharedPtr<FJsonValue>>* RedirectedValues = nullptr;
        const TArray<TSharedPtr<FJsonValue>>* UnmappedValues = nullptr;
        const TArray<TSharedPtr<FJsonValue>>* ReinstancedValues = nullptr;
        if (Overwrite)
        {
            Overwrite->TryGetArrayField(
                TEXT("redirectedReferencers"),
                RedirectedValues);
            Overwrite->TryGetArrayField(
                TEXT("unmappedReplacedObjects"),
                UnmappedValues);
            Overwrite->TryGetArrayField(
                TEXT("reinstancedInstances"),
                ReinstancedValues);
        }
        const TArray<FString> Redirected =
            RedirectedValues
                ? JsonStringArray(*RedirectedValues)
                : TArray<FString>();
        const TArray<FString> Unmapped =
            UnmappedValues
                ? JsonStringArray(*UnmappedValues)
                : TArray<FString>();
        const TArray<FString> Reinstanced =
            ReinstancedValues
                ? JsonStringArray(*ReinstancedValues)
                : TArray<FString>();
        if (V2Report)
            Scenario->SetObjectField(TEXT("v02Report"), V2Report);
        if (Overwrite)
            Scenario->SetObjectField(TEXT("overwrite"), Overwrite);
        Scenario->SetArrayField(
            TEXT("redirectedReferencersObserved"),
            RedirectedValues ? *RedirectedValues : TArray<TSharedPtr<FJsonValue>>());

        Record(
            Prefix + TEXT("V02OverwriteWaitingPersistence"),
            V2Code == 0 && V2Status == TEXT("waitingPersistence"),
            FString::Printf(
                TEXT("code=%d status=%s"),
                V2Code,
                *V2Status));
        Record(
            Prefix + TEXT("EveryReplacedObjectMapped"),
            Overwrite && UnmappedValues && Unmapped.Num() == 0,
            FString::Printf(
                TEXT("unmapped=%d values=%s"),
                Unmapped.Num(),
                *FString::Join(Unmapped, TEXT(","))));
        Record(
            Prefix + TEXT("ReinstancedInstancesContainTargetActor"),
            Reinstanced.Contains(OriginalTargetActorPath),
            FString::Printf(
                TEXT("expected=%s values=%s"),
                *OriginalTargetActorPath,
                *FString::Join(Reinstanced, TEXT(","))));

        FString DependentStatus;
        int32 DependentErrors = 0;
        int32 DependentWarnings = 0;
        const bool bDependentFound = FindRecompiledDependent(
            Overwrite,
            Child->GetPathName(),
            DependentStatus,
            DependentErrors,
            DependentWarnings);
        Record(
            Prefix + TEXT("RecompiledDependentsContainChild"),
            bDependentFound
                && (DependentStatus == TEXT("upToDate")
                    || DependentStatus == TEXT("upToDateWithWarnings")),
            FString::Printf(
                TEXT("found=%d status=%s errors=%d warnings=%d expected=%s"),
                bDependentFound,
                *DependentStatus,
                DependentErrors,
                DependentWarnings,
                *Child->GetPathName()));

        UBlueprint* NewTarget =
            LoadObject<UBlueprint>(nullptr, *ObjectPath(TargetPackage));
        UClass* NewGeneratedClass =
            NewTarget ? NewTarget->GeneratedClass.Get() : nullptr;
        Record(
            Prefix + TEXT("NewTargetGeneratedClassPublished"),
            NewGeneratedClass
                && NewGeneratedClass != OldGeneratedClass
                && !NewGeneratedClass->GetPathName().Contains(TEXT("NFReplaced_")),
            FString::Printf(
                TEXT("old=%s new=%s"),
                *OldGeneratedClassPath,
                NewGeneratedClass
                    ? *NewGeneratedClass->GetPathName()
                    : TEXT("null")));

        UClass* ChildGeneratedClass =
            Child->GeneratedClass.Get();
        UClass* ChildParent =
            Child->ParentClass.Get();
        UClass* ChildGeneratedParent =
            ChildGeneratedClass
                ? ChildGeneratedClass->GetSuperClass()
                : nullptr;
        const FString ChildParentPath =
            ChildParent ? ChildParent->GetPathName() : FString();
        const FString ChildGeneratedParentPath =
            ChildGeneratedParent
                ? ChildGeneratedParent->GetPathName()
                : FString();
        const FString ChildGeneratedClassPath =
            ChildGeneratedClass
                ? ChildGeneratedClass->GetPathName()
                : FString();
        Record(
            Prefix + TEXT("LoadedChildParentRepointed"),
            NewGeneratedClass
                && ChildParent == NewGeneratedClass
                && ChildGeneratedParent == NewGeneratedClass
                && !ChildParentPath.StartsWith(TEXT("/Engine/Transient"))
                && !ChildGeneratedParentPath.Contains(TEXT("NFReplaced_"))
                && !ChildGeneratedClassPath.StartsWith(TEXT("/Engine/Transient"))
                && !ChildGeneratedClassPath.Contains(TEXT("NFReplaced_"))
                && !Child->GetPathName().Contains(TEXT("NFReplaced_")),
            FString::Printf(
                TEXT("blueprintParent=%s generatedParent=%s expected=%s child=%s"),
                ChildParent
                    ? *ChildParentPath
                    : TEXT("null"),
                ChildGeneratedParent
                    ? *ChildGeneratedParentPath
                    : TEXT("null"),
                NewGeneratedClass
                    ? *NewGeneratedClass->GetPathName()
                    : TEXT("null"),
                *Child->GetPathName()));

        const TArray<AActor*> TargetActors =
            FindTaggedActors(World, FName(TargetInstanceTag));
        AActor* CurrentTargetActor =
            TargetActors.Num() == 1 ? TargetActors[0] : nullptr;
        UClass* CurrentTargetClass =
            CurrentTargetActor ? CurrentTargetActor->GetClass() : nullptr;
        const FString CurrentTargetClassPath =
            CurrentTargetClass
                ? CurrentTargetClass->GetPathName()
                : FString();
        Record(
            Prefix + TEXT("PlacedTargetInstanceReinstanced"),
            CurrentTargetActor
                && NewGeneratedClass
                && CurrentTargetClass == NewGeneratedClass
                && !CurrentTargetClassPath.StartsWith(TEXT("/Engine/Transient"))
                && !CurrentTargetClassPath.Contains(TEXT("NFReplaced_")),
            FString::Printf(
                TEXT("matches=%d actor=%s class=%s expected=%s"),
                TargetActors.Num(),
                *ActorPaths(TargetActors),
                CurrentTargetClass
                    ? *CurrentTargetClassPath
                    : TEXT("null"),
                NewGeneratedClass
                    ? *NewGeneratedClass->GetPathName()
                    : TEXT("null")));

        const TArray<AActor*> ChildActors =
            FindTaggedActors(World, FName(ChildInstanceTag));
        AActor* CurrentChildActor =
            ChildActors.Num() == 1 ? ChildActors[0] : nullptr;
        UClass* CurrentChildClass =
            CurrentChildActor ? CurrentChildActor->GetClass() : nullptr;
        UClass* CurrentChildGeneratedClass =
            Child->GeneratedClass.Get();
        UClass* CurrentChildGeneratedParent =
            CurrentChildGeneratedClass
                ? CurrentChildGeneratedClass->GetSuperClass()
                : nullptr;
        const FString CurrentChildClassPath =
            CurrentChildClass
                ? CurrentChildClass->GetPathName()
                : FString();
        Record(
            Prefix + TEXT("PlacedChildInstanceRecompiled"),
            CurrentChildActor
                && CurrentChildGeneratedClass
                && CurrentChildClass == CurrentChildGeneratedClass
                && CurrentChildGeneratedParent == NewGeneratedClass
                && !CurrentChildClassPath.StartsWith(TEXT("/Engine/Transient"))
                && !CurrentChildClassPath.Contains(TEXT("NFReplaced_")),
            FString::Printf(
                TEXT("matches=%d actor=%s class=%s generated=%s generatedParent=%s"),
                ChildActors.Num(),
                *ActorPaths(ChildActors),
                CurrentChildClass
                    ? *CurrentChildClassPath
                    : TEXT("null"),
                CurrentChildGeneratedClass
                    ? *CurrentChildGeneratedClass->GetPathName()
                    : TEXT("null"),
                CurrentChildGeneratedParent
                    ? *CurrentChildGeneratedParent->GetPathName()
                    : TEXT("null")));

        if (bChangeLayout)
        {
            FProperty* CountProperty =
                NewGeneratedClass
                    ? NewGeneratedClass->FindPropertyByName(
                          FName(TEXT("OvrAddedCount")))
                    : nullptr;
            UObject* ChildCdo =
                CurrentChildGeneratedClass
                    ? CurrentChildGeneratedClass->GetDefaultObject()
                    : nullptr;
            int32* ParentValue =
                CountProperty && NewGeneratedClass
                    ? CountProperty->ContainerPtrToValuePtr<int32>(
                          NewGeneratedClass->GetDefaultObject())
                    : nullptr;
            int32* CdoValue =
                CountProperty && ChildCdo && ChildCdo->GetClass()->IsChildOf(NewGeneratedClass)
                    ? CountProperty->ContainerPtrToValuePtr<int32>(ChildCdo)
                    : nullptr;
            int32* InstanceValue =
                CountProperty && CurrentChildActor && CurrentChildActor->IsA(NewGeneratedClass)
                    ? CountProperty->ContainerPtrToValuePtr<int32>(
                          CurrentChildActor)
                    : nullptr;
            Record(
                Prefix + TEXT("NewLayoutVariableDeclared"),
                NewGeneratedClass && CountProperty != nullptr,
                FString::Printf(
                    TEXT("class=%s property=%s"),
                    NewGeneratedClass
                        ? *NewGeneratedClass->GetPathName()
                        : TEXT("null"),
                    CountProperty ? TEXT("OvrAddedCount") : TEXT("missing")));
            Record(
                Prefix + TEXT("ChildCdoAndInstanceHaveDefaultSeven"),
                ParentValue && CdoValue && InstanceValue
                    && *ParentValue == 7
                    && *CdoValue == 7
                    && *InstanceValue == 7,
                FString::Printf(
                    TEXT("parent=%d cdo=%d instance=%d"),
                    ParentValue ? *ParentValue : -1,
                    CdoValue ? *CdoValue : -1,
                    InstanceValue ? *InstanceValue : -1));
        }

        FCompilerResultsLog Recompile;
        Recompile.SetSourcePath(Child->GetPathName());
        FKismetEditorUtilities::CompileBlueprint(
            Child,
            EBlueprintCompileOptions::None,
            &Recompile);
        Record(
            Prefix + TEXT("ChildRecompileHasNoErrors"),
            Recompile.NumErrors == 0 && Child->Status != BS_Error,
            FString::Printf(
                TEXT("errors=%d status=%d"),
                Recompile.NumErrors,
                static_cast<int32>(Child->Status)));

        GLog->RemoveOutputDevice(&EnsureCapture);
        const TArray<FString> EnsureLines = EnsureCapture.Lines();
        Scenario->SetArrayField(
            TEXT("ensureConditionFailedLines"),
            [&]()
            {
                TArray<TSharedPtr<FJsonValue>> Values;
                for (const FString& Line : EnsureLines)
                    Values.Add(MakeShared<FJsonValueString>(Line));
                return Values;
            }());
        Record(
            Prefix + TEXT("NoEnsureConditionFailed"),
            EnsureLines.Num() == 0,
            FString::Join(EnsureLines, TEXT(" | ")));

        FString FinalChildFilename;
        Error.Reset();
        const bool FinalChildSaved =
            SaveAsset(Child, FinalChildFilename, Error);
        FString FinalMapFilename;
        FString FinalMapError;
        const bool FinalMapSaved =
            World
            && UEditorLoadingAndSavingUtils::SaveMap(World, MapPackage);
        if (!FinalMapSaved)
            FinalMapError = TEXT("SaveMap failed");
        FinalMapFilename =
            AssetFilename(MapPackage, FPackageName::GetMapPackageExtension());
        const FString FinalChildSha =
            NodeForgePrototype::FileSha256(FinalChildFilename);
        const FString FinalMapSha =
            NodeForgePrototype::FileSha256(FinalMapFilename);
        Record(
            Prefix + TEXT("ChildAndMapSavedAfterAssertions"),
            FinalChildSaved
                && FinalMapSaved
                && FinalChildSha.Len() == 64
                && FinalMapSha.Len() == 64,
            FString::Printf(
                TEXT("childSaved=%d mapSaved=%d childSha=%s mapSha=%s childError=%s mapError=%s"),
                FinalChildSaved,
                FinalMapSaved,
                *FinalChildSha,
                *FinalMapSha,
                *Error,
                *FinalMapError));

        Scenario->SetStringField(
            TEXT("newGeneratedClass"),
            NewGeneratedClass
                ? NewGeneratedClass->GetPathName()
                : FString());
        Scenario->SetStringField(
            TEXT("childBlueprint"),
            Child->GetPathName());
        Scenario->SetStringField(
            TEXT("childGeneratedClass"),
            Child->GeneratedClass
                ? Child->GeneratedClass->GetPathName()
                : FString());
        Scenario->SetStringField(TEXT("childFile"), FinalChildFilename);
        Scenario->SetStringField(TEXT("childFileSha256"), FinalChildSha);
        Scenario->SetStringField(TEXT("mapFile"), FinalMapFilename);
        Scenario->SetStringField(TEXT("mapFileSha256"), FinalMapSha);
        return true;
    };

    RunScenario(TEXT("A"), TagA, false);
    RunScenario(TEXT("B"), TagB, true);
    Result->SetStringField(
        TEXT("scope"),
        TEXT("One process: scenario A same-layout overwrite and scenario B layout-changing overwrite. Each scenario generates v01, loads a child Blueprint with a parent-event call and two level instances, overwrites in place with v02, checks live parent/instance/layout state, saves child and map, and records module identity and file SHAs. CheckReload.py separately verifies new-process reload."));
    return Finish();
}
#endif
