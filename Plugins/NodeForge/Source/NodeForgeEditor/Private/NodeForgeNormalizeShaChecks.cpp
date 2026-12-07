// Project-owned regression for panel-side SHA normalization before strict execution.
#include "NodeForgePrototype.h"
#include "NodeForgeInstallation.h"
#include "NodeForgeGraphCodec.h"
#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/Texture2D.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Materials/MaterialFunction.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FNodeForgeNormalizeShaRewriteTest,
    "NodeForge.NormalizeShaRewrite",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

namespace NodeForgeNormalizeShaChecksPrivate
{
enum class EShaInputState : uint8
{
    Missing,
    Wrong,
    Correct
};

TSharedPtr<FJsonObject> ReadJson(const FString& Path)
{
    FString Text;
    TSharedPtr<FJsonObject> Json;
    if (FFileHelper::LoadFileToString(Text, *Path))
        FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Json);
    return Json;
}

TSharedPtr<FJsonObject> ReadJsonText(const FString& Text)
{
    TSharedPtr<FJsonObject> Json;
    FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Json);
    return Json;
}

FString ObjectPath(const FString& PackageName)
{
    return PackageName + TEXT(".") + FPackageName::GetShortName(PackageName);
}

FString AssetFilename(const FString& PackageName)
{
    return FPaths::ConvertRelativePathToFull(
        FPackageName::LongPackageNameToFilename(PackageName, FPackageName::GetAssetPackageExtension()));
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
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    Args.SaveFlags = SAVE_None;
    Args.bWarnOfLongFilename = false;
    if (!UPackage::SavePackage(Package, Asset, *OutFilename, Args))
    {
        Error = FString::Printf(TEXT("SavePackage failed for %s"), *Package->GetName());
        return false;
    }
    return true;
}

TSharedPtr<FJsonObject> MaterialSettings()
{
    auto Settings = MakeShared<FJsonObject>();
    Settings->SetStringField(TEXT("domain"), TEXT("Surface"));
    Settings->SetStringField(TEXT("blend"), TEXT("Opaque"));
    Settings->SetStringField(TEXT("shading"), TEXT("Unlit"));
    Settings->SetBoolField(TEXT("twoSided"), false);
    return Settings;
}

TSharedPtr<FJsonObject> BaseMaterialDocument(
    int32 Version,
    const FString& CatalogDigest,
    const FString& AssetPath,
    const FString& RequestId)
{
    auto Root = MakeShared<FJsonObject>();
    Root->SetStringField(TEXT("format"), TEXT("NodeForgeGraph"));
    Root->SetNumberField(TEXT("version"), Version);
    Root->SetStringField(TEXT("requestId"), RequestId);
    Root->SetStringField(TEXT("catalogDigest"), CatalogDigest);
    if (Version == 3)
    {
        auto Target = MakeShared<FJsonObject>();
        Target->SetStringField(TEXT("assetPath"), AssetPath);
        Root->SetObjectField(TEXT("target"), Target);
        auto Asset = MakeShared<FJsonObject>();
        Asset->SetStringField(TEXT("type"), TEXT("Material"));
        Asset->SetObjectField(TEXT("settings"), MaterialSettings());
        Root->SetObjectField(TEXT("asset"), Asset);
    }
    else
    {
        Root->SetStringField(TEXT("assetType"), TEXT("Material"));
        Root->SetStringField(TEXT("assetPath"), AssetPath);
        Root->SetObjectField(TEXT("settings"), MaterialSettings());
    }
    return Root;
}

void SetShaState(
    const TSharedPtr<FJsonObject>& Object,
    const TCHAR* Field,
    EShaInputState State,
    const FString& CorrectSha)
{
    if (State == EShaInputState::Missing)
        return;
    Object->SetStringField(
        Field,
        State == EShaInputState::Wrong ? FString::ChrN(64, TEXT('1')) : CorrectSha);
}

TSharedPtr<FJsonObject> MaterialFunctionDocumentV2(
    const FString& CatalogDigest,
    EShaInputState State,
    const FString& CorrectSha,
    const TCHAR* RequestId)
{
    const auto Root = BaseMaterialDocument(
        2,
        CatalogDigest,
        TEXT("/Game/NodeForge/Materials/M_ShaProbeFunction/M_ShaProbeFunction"),
        RequestId);
    auto Properties = MakeShared<FJsonObject>();
    Properties->SetStringField(TEXT("MaterialFunction"), TEXT("MF_ShaProbe"));
    SetShaState(Properties, TEXT("FunctionAssetSha256"), State, CorrectSha);
    auto Node = MakeShared<FJsonObject>();
    Node->SetStringField(TEXT("id"), TEXT("Function"));
    Node->SetStringField(
        TEXT("class"),
        TEXT("/Script/Engine.MaterialExpressionMaterialFunctionCall"));
    Node->SetObjectField(TEXT("properties"), Properties);
    Root->SetArrayField(
        TEXT("nodes"),
        {MakeShared<FJsonValueObject>(Node)});
    Root->SetArrayField(TEXT("edges"), {});
    return Root;
}

TSharedPtr<FJsonObject> MaterialFunctionDocumentV3(
    const FString& CatalogDigest,
    EShaInputState State,
    const FString& CorrectSha,
    const TCHAR* RequestId)
{
    const auto Root = BaseMaterialDocument(
        3,
        CatalogDigest,
        TEXT("/Game/NodeForge/Materials/M_ShaProbeBinding/M_ShaProbeBinding"),
        RequestId);
    auto Binding = MakeShared<FJsonObject>();
    Binding->SetStringField(TEXT("kind"), TEXT("MaterialFunction"));
    Binding->SetStringField(TEXT("path"), TEXT("MF_ShaProbe"));
    SetShaState(Binding, TEXT("assetSha256"), State, CorrectSha);
    auto Node = MakeShared<FJsonObject>();
    Node->SetStringField(TEXT("id"), TEXT("Function"));
    Node->SetStringField(
        TEXT("class"),
        TEXT("/Script/Engine.MaterialExpressionMaterialFunctionCall"));
    Node->SetObjectField(TEXT("properties"), MakeShared<FJsonObject>());
    Node->SetObjectField(TEXT("binding"), Binding);
    auto Graph = MakeShared<FJsonObject>();
    Graph->SetStringField(TEXT("id"), TEXT("MaterialGraph"));
    Graph->SetStringField(TEXT("kind"), TEXT("Material"));
    Graph->SetArrayField(TEXT("nodes"), {MakeShared<FJsonValueObject>(Node)});
    Graph->SetArrayField(TEXT("edges"), {});
    Root->SetArrayField(TEXT("graphs"), {MakeShared<FJsonValueObject>(Graph)});
    return Root;
}

TSharedPtr<FJsonObject> InstanceTextureDocument(
    const FString& CatalogDigest,
    const FString& TexturePath,
    const TCHAR* RequestId)
{
    auto Root = MakeShared<FJsonObject>();
    Root->SetStringField(TEXT("format"), TEXT("NodeForgeGraph"));
    Root->SetNumberField(TEXT("version"), 2);
    Root->SetStringField(TEXT("requestId"), RequestId);
    Root->SetStringField(TEXT("assetType"), TEXT("MaterialInstance"));
    Root->SetStringField(
        TEXT("assetPath"),
        TEXT("/Game/NodeForge/Materials/M_ShaProbeInstance/MI_ShaProbeInstance"));
    Root->SetStringField(TEXT("catalogDigest"), CatalogDigest);
    auto Settings = MakeShared<FJsonObject>();
    auto Textures = MakeShared<FJsonObject>();
    Textures->SetStringField(TEXT("SurfaceTexture"), TexturePath);
    Settings->SetObjectField(TEXT("textureParameters"), Textures);
    Settings->SetObjectField(TEXT("scalarParameters"), MakeShared<FJsonObject>());
    Settings->SetObjectField(TEXT("vectorParameters"), MakeShared<FJsonObject>());
    Root->SetObjectField(TEXT("settings"), Settings);
    Root->SetArrayField(TEXT("nodes"), {});
    Root->SetArrayField(TEXT("edges"), {});
    return Root;
}

TSharedPtr<FJsonObject> MaterialTextureDocument(
    const FString& CatalogDigest,
    const FString& TexturePath,
    const TCHAR* RequestId)
{
    const auto Root = BaseMaterialDocument(
        2,
        CatalogDigest,
        TEXT("/Game/NodeForge/Materials/M_ShaProbeTexture/M_ShaProbeTexture"),
        RequestId);
    auto Properties = MakeShared<FJsonObject>();
    Properties->SetStringField(TEXT("Texture"), TexturePath);
    Properties->SetStringField(TEXT("ParameterName"), TEXT("SurfaceTexture"));
    auto Node = MakeShared<FJsonObject>();
    Node->SetStringField(TEXT("id"), TEXT("Image"));
    Node->SetStringField(
        TEXT("class"),
        TEXT("/Script/Engine.MaterialExpressionTextureObjectParameter"));
    Node->SetObjectField(TEXT("properties"), Properties);
    Root->SetArrayField(
        TEXT("nodes"),
        {MakeShared<FJsonValueObject>(Node)});
    Root->SetArrayField(TEXT("edges"), {});
    return Root;
}

const TCHAR* StateName(EShaInputState State)
{
    switch (State)
    {
    case EShaInputState::Missing:
        return TEXT("missing");
    case EShaInputState::Wrong:
        return TEXT("wrong");
    case EShaInputState::Correct:
        return TEXT("correct");
    default:
        return TEXT("unknown");
    }
}
}

bool FNodeForgeNormalizeShaRewriteTest::RunTest(const FString& Parameters)
{
    using namespace NodeForgeNormalizeShaChecksPrivate;
    FString Output;
    const FString Workspace = NodeForgePrototype::WorkspaceDirectory();
    const FString ReportsRoot = FPaths::ConvertRelativePathToFull(Workspace / TEXT("Reports"));
    if (!FParse::Value(FCommandLine::Get(), TEXT("NFNormalizeShaReport="), Output)
        || Workspace.IsEmpty()
        || IFileManager::Get().FileExists(*Output)
        || !FPaths::IsUnderDirectory(FPaths::ConvertRelativePathToFull(Output), ReportsRoot))
    {
        AddError(TEXT("Use a fresh NFNormalizeShaReport in workspace Reports."));
        return false;
    }

    const FString Work =
        FPaths::GetPath(Output) / (FPaths::GetBaseFilename(Output) + TEXT("Evidence"));
    const FString FunctionPackage =
        TEXT("/Game/NodeForge/Functions/MF_ShaProbe/MF_ShaProbe");
    const FString TexturePackage =
        TEXT("/Game/NodeForge/Textures/T_ShaProbe/T_ShaProbe");

    TArray<TSharedPtr<FJsonValue>> Rows;
    auto Result = MakeShared<FJsonObject>();
    Result->SetStringField(TEXT("test"), TEXT("NodeForge.NormalizeShaRewrite"));
    Result->SetStringField(TEXT("report"), FPaths::ConvertRelativePathToFull(Output));
    Result->SetStringField(
        TEXT("textureShaBehavior"),
        TEXT("The inspected branches resolve only texture paths. No settings.textureParameters SHA field and no node.Texture SHA rewrite branch exist, so these cases do not invent one."));

    auto AddCheck = [](
                        TArray<TSharedPtr<FJsonValue>>& Checks,
                        bool& bAllPassed,
                        const FString& Assertion,
                        bool Passed,
                        const FString& Detail)
    {
        bAllPassed &= Passed;
        auto Check = MakeShared<FJsonObject>();
        Check->SetStringField(TEXT("assertion"), Assertion);
        Check->SetBoolField(TEXT("passed"), Passed);
        if (!Detail.IsEmpty())
            Check->SetStringField(TEXT("detail"), Detail);
        Checks.Add(MakeShared<FJsonValueObject>(Check));
    };

    auto AddCase = [&](const FString& Name, const TSharedPtr<FJsonObject>& Details, TArray<TSharedPtr<FJsonValue>> Checks)
    {
        bool Passed = true;
        for (const TSharedPtr<FJsonValue>& Value : Checks)
        {
            bool CheckPassed = false;
            if (Value)
                CheckPassed = Value->AsObject()->GetBoolField(TEXT("passed"));
            Passed &= CheckPassed;
            if (!CheckPassed)
            {
                FString Assertion;
                Value->AsObject()->TryGetStringField(TEXT("assertion"), Assertion);
                AddError(Name + TEXT(": ") + Assertion);
            }
        }
        auto Row = Details ? Details : MakeShared<FJsonObject>();
        Row->SetStringField(TEXT("case"), Name);
        Row->SetBoolField(TEXT("passed"), Passed);
        Row->SetArrayField(TEXT("checks"), MoveTemp(Checks));
        Rows.Add(MakeShared<FJsonValueObject>(Row));
        return Passed;
    };

    auto Finish = [&]() -> bool
    {
        Result->SetStringField(TEXT("status"), HasAnyErrors() ? TEXT("failed") : TEXT("passed"));
        Result->SetArrayField(TEXT("cases"), Rows);
        const FString Module =
            FModuleManager::Get().GetModuleFilename(TEXT("NodeForgeEditor"));
        Result->SetStringField(TEXT("moduleFilename"), Module);
        Result->SetStringField(
            TEXT("moduleFileSha256"),
            NodeForgePrototype::FileSha256(Module));
        Result->SetNumberField(TEXT("pid"), FPlatformProcess::GetCurrentProcessId());
        const bool Written = NodeForgePrototype::WriteJson(Result, Output);
        if (!Written)
            AddError(TEXT("Failed to write normalization evidence report."));
        return Written && !HasAnyErrors();
    };

    FString CatalogDigest;
    FString Error;
    if (!NodeForgeInstallation::CatalogIdentity(CatalogDigest, Error)
        || CatalogDigest.Len() != 64)
    {
        AddError(TEXT("CatalogIdentity: ") + Error);
        return Finish();
    }
    Result->SetStringField(TEXT("catalogDigest"), CatalogDigest);

    auto AssetEvidence = MakeShared<FJsonObject>();
    Result->SetObjectField(TEXT("assets"), AssetEvidence);

    bool CreatedFunction = false;
    bool FunctionSaved = false;
    FString FunctionSavedFile;
    FString FunctionSaveError;
    UMaterialFunction* Function = nullptr;
    if (FPackageName::DoesPackageExist(FunctionPackage))
    {
        Function = LoadObject<UMaterialFunction>(nullptr, *ObjectPath(FunctionPackage));
    }
    else if (!FindPackage(nullptr, *FunctionPackage))
    {
        UPackage* Package = CreatePackage(*FunctionPackage);
        Function = NewObject<UMaterialFunction>(
            Package,
            FName(TEXT("MF_ShaProbe")),
            RF_Public | RF_Standalone | RF_Transactional);
        Function->Description = TEXT("NodeForge SHA normalization probe");
        FAssetRegistryModule::AssetCreated(Function);
        FunctionSaved = SaveAsset(Function, FunctionSavedFile, FunctionSaveError);
        CreatedFunction = FunctionSaved;
    }
    if (!Function || (!FPackageName::DoesPackageExist(FunctionPackage) && !FunctionSaved))
    {
        AddError(TEXT("MaterialFunction fixture missing, unsupported, or unsaved: ") + FunctionSaveError);
        return Finish();
    }
    const FString FunctionFile = AssetFilename(FunctionPackage);
    const FString FunctionSha = NodeForgePrototype::FileSha256(FunctionFile);
    AssetEvidence->SetStringField(TEXT("materialFunction"), Function->GetPathName());
    AssetEvidence->SetStringField(TEXT("materialFunctionFile"), FunctionFile);
    AssetEvidence->SetStringField(TEXT("materialFunctionSha256"), FunctionSha);
    AssetEvidence->SetBoolField(TEXT("materialFunctionCreated"), CreatedFunction);
    if (FunctionSha.Len() != 64)
    {
        AddError(TEXT("MaterialFunction fixture did not save a readable SHA-256."));
        return Finish();
    }

    bool CreatedTexture = false;
    bool TextureSaved = false;
    FString TextureSavedFile;
    FString TextureSaveError;
    UTexture2D* Texture = nullptr;
    if (FPackageName::DoesPackageExist(TexturePackage))
    {
        Texture = LoadObject<UTexture2D>(nullptr, *ObjectPath(TexturePackage));
    }
    else if (!FindPackage(nullptr, *TexturePackage))
    {
        UPackage* Package = CreatePackage(*TexturePackage);
        Texture = NewObject<UTexture2D>(
            Package,
            FName(TEXT("T_ShaProbe")),
            RF_Public | RF_Standalone);
        TArray<uint8> Pixels;
        Pixels.SetNumZeroed(2 * 2 * 4);
        for (int32 Index = 3; Index < Pixels.Num(); Index += 4)
            Pixels[Index] = 255;
        Texture->Source.Init(2, 2, 1, 1, TSF_BGRA8, Pixels.GetData());
        Texture->SRGB = true;
        FAssetRegistryModule::AssetCreated(Texture);
        TextureSaved = SaveAsset(Texture, TextureSavedFile, TextureSaveError);
        CreatedTexture = TextureSaved;
    }
    if (!Texture || (!FPackageName::DoesPackageExist(TexturePackage) && !TextureSaved))
    {
        AddError(TEXT("Texture2D fixture missing, unsupported, or unsaved: ") + TextureSaveError);
        return Finish();
    }
    const FString TextureFile = AssetFilename(TexturePackage);
    const FString TextureSha = NodeForgePrototype::FileSha256(TextureFile);
    AssetEvidence->SetStringField(TEXT("texture"), Texture->GetPathName());
    AssetEvidence->SetStringField(TEXT("textureFile"), TextureFile);
    AssetEvidence->SetStringField(TEXT("textureFileSha256"), TextureSha);
    AssetEvidence->SetBoolField(TEXT("textureCreated"), CreatedTexture);
    if (TextureSha.Len() != 64)
    {
        AddError(TEXT("Texture2D fixture did not save a readable SHA-256."));
        return Finish();
    }

    FString ExpectedFunctionObject;
    FString ExpectedFunctionSha;
    FString ExpectedTextureObject;
    FString ExpectedTextureSha;
    if (!NodeForgePrototype::ResolveAssetObjectPathAndSha256(
            TEXT("MF_ShaProbe"),
            TEXT("/Game/NodeForge"),
            TEXT("MaterialFunction"),
            ExpectedFunctionObject,
            ExpectedFunctionSha)
        || !NodeForgePrototype::ResolveAssetObjectPathAndSha256(
            TEXT("T_ShaProbe"),
            TEXT("/Game/NodeForge"),
            TEXT("Texture2D"),
            ExpectedTextureObject,
            ExpectedTextureSha))
    {
        AddError(TEXT("Short-name fixture resolution failed."));
        return Finish();
    }
    AssetEvidence->SetStringField(TEXT("resolvedMaterialFunction"), ExpectedFunctionObject);
    AssetEvidence->SetStringField(TEXT("resolvedTexture"), ExpectedTextureObject);
    AssetEvidence->SetStringField(TEXT("resolvedMaterialFunctionSha256"), ExpectedFunctionSha);
    AssetEvidence->SetStringField(TEXT("resolvedTextureSha256"), ExpectedTextureSha);
    if (FunctionSha != ExpectedFunctionSha || TextureSha != ExpectedTextureSha)
    {
        AddError(TEXT("Resolved fixture SHA-256 differs from the saved asset file."));
        return Finish();
    }

    auto RunShaCase = [&](
                           const FString& Name,
                           const TSharedPtr<FJsonObject>& Document,
                           EShaInputState State,
                           const FString& FieldLabel,
                           const FString& PathChangeLabel,
                           const TFunction<bool(
                               const TSharedPtr<FJsonObject>&,
                               FString&,
                               FString&,
                               bool&)>& Extract)
    {
        auto Details = MakeShared<FJsonObject>();
        Details->SetStringField(TEXT("field"), FieldLabel);
        Details->SetStringField(TEXT("state"), StateName(State));
        Details->SetBoolField(TEXT("shaBranch"), true);
        TArray<TSharedPtr<FJsonValue>> Checks;
        bool bAllPassed = true;

        const FString RawFile = Work / (Name + TEXT(".raw.json"));
        const bool RawSaved =
            NodeForgePrototype::WriteJson(Document.ToSharedRef(), RawFile);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("raw input saved"),
            RawSaved,
            RawFile);

        FString RawText;
        FString NormalizedText;
        TArray<FString> Changes;
        const bool Serialized =
            FJsonSerializer::Serialize(
                Document.ToSharedRef(),
                TJsonWriterFactory<>::Create(&RawText));
        const bool Changed = Serialized
            && NodeForgeGraphCodec::NormalizeDraftText(
                RawText,
                TEXT("/Game/NodeForge"),
                CatalogDigest,
                NormalizedText,
                Changes);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("normalization produced a document"),
            Changed && !NormalizedText.IsEmpty(),
            FString::Printf(
                TEXT("serialized=%d changed=%d changes=%s"),
                Serialized,
                Changed,
                *FString::Join(Changes, TEXT(" | "))));

        const TSharedPtr<FJsonObject> Parsed =
            ReadJsonText(Changed ? NormalizedText : RawText);
        const FString NormalizedFile = Work / (Name + TEXT(".normalized.json"));
        if (Parsed)
            NodeForgePrototype::WriteJson(Parsed.ToSharedRef(), NormalizedFile);

        FString ActualPath;
        FString ActualSha;
        bool HasSha = false;
        const bool Extracted =
            Parsed && Extract(Parsed, ActualPath, ActualSha, HasSha);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("normalized field extracted"),
            Extracted,
            NormalizedFile);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("short name resolved to full object path"),
            ActualPath == ExpectedFunctionObject,
            FString::Printf(
                TEXT("actual=%s expected=%s"),
                *ActualPath,
                *ExpectedFunctionObject));
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("SHA equals disk SHA-256"),
            HasSha && ActualSha == FunctionSha,
            FString::Printf(
                TEXT("actual=%s expected=%s"),
                *ActualSha,
                *FunctionSha));
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("path resolution is reported"),
            Changes.ContainsByPredicate(
                [&](const FString& Change)
                {
                    return Change.Contains(PathChangeLabel, ESearchCase::CaseSensitive);
                }),
            FString::Join(Changes, TEXT(" | ")));

        if (State == EShaInputState::Missing)
        {
            const bool LabelOnly = Changes.ContainsByPredicate(
                [&](const FString& Change)
                {
                    return Change.Equals(FieldLabel, ESearchCase::CaseSensitive);
                });
            AddCheck(
                Checks,
                bAllPassed,
                TEXT("missing SHA change names only the field"),
                LabelOnly
                    && !Changes.ContainsByPredicate(
                        [&](const FString& Change)
                        {
                            return Change.Contains(FieldLabel, ESearchCase::CaseSensitive)
                                && Change.Contains(TEXT("改写"));
                        }),
                FString::Join(Changes, TEXT(" | ")));
        }
        else if (State == EShaInputState::Wrong)
        {
            const FString ExpectedChange = FString::Printf(
                TEXT("%s 已按磁盘文件改写（原 11111111… → %s…）"),
                *FieldLabel,
                *FunctionSha.Left(8));
            AddCheck(
                Checks,
                bAllPassed,
                TEXT("wrong SHA change explains old and new values"),
                Changes.ContainsByPredicate(
                    [&](const FString& Change)
                    {
                        return Change.Equals(ExpectedChange, ESearchCase::CaseSensitive);
                    }),
                FString::Printf(
                    TEXT("expected=%s actual=%s"),
                    *ExpectedChange,
                    *FString::Join(Changes, TEXT(" | "))));
        }
        else
        {
            AddCheck(
                Checks,
                bAllPassed,
                TEXT("correct SHA is not rewritten"),
                !Changes.ContainsByPredicate(
                    [&](const FString& Change)
                    {
                        return Change.Contains(FieldLabel, ESearchCase::CaseSensitive);
                    }),
                FString::Join(Changes, TEXT(" | ")));
        }

        Details->SetStringField(TEXT("actualPath"), ActualPath);
        Details->SetStringField(TEXT("actualSha256"), ActualSha);
        Details->SetArrayField(
            TEXT("changes"),
            [&]()
            {
                TArray<TSharedPtr<FJsonValue>> Values;
                for (const FString& Change : Changes)
                    Values.Add(MakeShared<FJsonValueString>(Change));
                return Values;
            }());
        return AddCase(Name, Details, MoveTemp(Checks));
    };

    for (const EShaInputState State :
         {EShaInputState::Missing, EShaInputState::Wrong, EShaInputState::Correct})
    {
        const FString Suffix = StateName(State);
        const FString Name = TEXT("V2Function_") + Suffix;
        const auto Document = MaterialFunctionDocumentV2(
            CatalogDigest,
            State,
            FunctionSha,
            *FString(TEXT("ShaProbeV2") + Suffix));
        RunShaCase(
            Name,
            Document,
            State,
            TEXT("node.FunctionAssetSha256"),
            TEXT("node.MaterialFunction"),
            [](
                const TSharedPtr<FJsonObject>& Parsed,
                FString& OutPath,
                FString& OutSha,
                bool& bOutHasSha)
            {
                const auto Nodes = Parsed->GetArrayField(TEXT("nodes"));
                if (Nodes.IsEmpty())
                    return false;
                const auto Node = Nodes[0]->AsObject();
                const auto Properties = Node->GetObjectField(TEXT("properties"));
                bOutHasSha = Properties->HasField(TEXT("FunctionAssetSha256"));
                Properties->TryGetStringField(TEXT("MaterialFunction"), OutPath);
                Properties->TryGetStringField(TEXT("FunctionAssetSha256"), OutSha);
                return !OutPath.IsEmpty();
            });
    }

    for (const EShaInputState State :
         {EShaInputState::Missing, EShaInputState::Wrong, EShaInputState::Correct})
    {
        const FString Suffix = StateName(State);
        const FString Name = TEXT("V3Binding_") + Suffix;
        const auto Document = MaterialFunctionDocumentV3(
            CatalogDigest,
            State,
            FunctionSha,
            *FString(TEXT("ShaProbeV3") + Suffix));
        RunShaCase(
            Name,
            Document,
            State,
            TEXT("node.binding.assetSha256"),
            TEXT("node.binding.path"),
            [](
                const TSharedPtr<FJsonObject>& Parsed,
                FString& OutPath,
                FString& OutSha,
                bool& bOutHasSha)
            {
                const auto Graphs = Parsed->GetArrayField(TEXT("graphs"));
                if (Graphs.IsEmpty())
                    return false;
                const auto Graph = Graphs[0]->AsObject();
                const auto Nodes = Graph->GetArrayField(TEXT("nodes"));
                if (Nodes.IsEmpty())
                    return false;
                const auto Binding = Nodes[0]->AsObject()->GetObjectField(TEXT("binding"));
                bOutHasSha = Binding->HasField(TEXT("assetSha256"));
                Binding->TryGetStringField(TEXT("path"), OutPath);
                Binding->TryGetStringField(TEXT("assetSha256"), OutSha);
                return !OutPath.IsEmpty();
            });
    }

    auto RunTexturePathCase = [&](
                                  const FString& Name,
                                  const TSharedPtr<FJsonObject>& Document,
                                  const FString& ExpectedChange,
                                  const TFunction<bool(
                                      const TSharedPtr<FJsonObject>&,
                                      FString&,
                                      bool&)>& Extract)
    {
        auto Details = MakeShared<FJsonObject>();
        Details->SetStringField(TEXT("field"), ExpectedChange);
        Details->SetStringField(TEXT("state"), TEXT("short-name"));
        Details->SetBoolField(TEXT("shaBranch"), false);
        Details->SetStringField(
            TEXT("shaNote"),
            TEXT("No SHA field or rewrite branch exists for this texture path field."));
        TArray<TSharedPtr<FJsonValue>> Checks;
        bool bAllPassed = true;

        const FString RawFile = Work / (Name + TEXT(".raw.json"));
        const bool RawSaved =
            NodeForgePrototype::WriteJson(Document.ToSharedRef(), RawFile);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("raw input saved"),
            RawSaved,
            RawFile);
        FString RawText;
        FString NormalizedText;
        TArray<FString> Changes;
        const bool Serialized =
            FJsonSerializer::Serialize(
                Document.ToSharedRef(),
                TJsonWriterFactory<>::Create(&RawText));
        const bool Changed = Serialized
            && NodeForgeGraphCodec::NormalizeDraftText(
                RawText,
                TEXT("/Game/NodeForge"),
                CatalogDigest,
                NormalizedText,
                Changes);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("normalization resolved the short texture name"),
            Changed && !NormalizedText.IsEmpty(),
            FString::Join(Changes, TEXT(" | ")));
        const TSharedPtr<FJsonObject> Parsed =
            ReadJsonText(Changed ? NormalizedText : RawText);
        FString ActualPath;
        bool HasSha = false;
        const bool Extracted =
            Parsed && Extract(Parsed, ActualPath, HasSha);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("texture field extracted"),
            Extracted,
            ActualPath);
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("texture path equals resolved full object path"),
            ActualPath == ExpectedTextureObject,
            FString::Printf(
                TEXT("actual=%s expected=%s"),
                *ActualPath,
                *ExpectedTextureObject));
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("texture branch adds no invented SHA field"),
            !HasSha
                && !Changes.ContainsByPredicate(
                    [](const FString& Change)
                    {
                        return Change.Contains(TEXT("Sha256"), ESearchCase::IgnoreCase);
                    }),
            FString::Join(Changes, TEXT(" | ")));
        AddCheck(
            Checks,
            bAllPassed,
            TEXT("texture path resolution is reported"),
            Changes.ContainsByPredicate(
                [&](const FString& Change)
                {
                    return Change.Contains(ExpectedChange, ESearchCase::CaseSensitive);
                }),
            FString::Join(Changes, TEXT(" | ")));

        Details->SetStringField(TEXT("actualPath"), ActualPath);
        Details->SetArrayField(
            TEXT("changes"),
            [&]()
            {
                TArray<TSharedPtr<FJsonValue>> Values;
                for (const FString& Change : Changes)
                    Values.Add(MakeShared<FJsonValueString>(Change));
                return Values;
            }());
        return AddCase(Name, Details, MoveTemp(Checks));
    };

    const auto InstanceTexture = InstanceTextureDocument(
        CatalogDigest,
        TEXT("T_ShaProbe"),
        TEXT("ShaProbeTextureParam"));
    RunTexturePathCase(
        TEXT("InstanceTextureParameter"),
        InstanceTexture,
        TEXT("settings.textureParameters"),
        [](
            const TSharedPtr<FJsonObject>& Parsed,
            FString& OutPath,
            bool& bOutHasSha)
        {
            const auto Settings = Parsed->GetObjectField(TEXT("settings"));
            const auto Textures = Settings->GetObjectField(TEXT("textureParameters"));
            bOutHasSha = Textures->HasField(TEXT("assetSha256"))
                || Textures->HasField(TEXT("TextureSha256"));
            return Textures->TryGetStringField(TEXT("SurfaceTexture"), OutPath);
        });

    const auto NodeTexture = MaterialTextureDocument(
        CatalogDigest,
        TEXT("T_ShaProbe"),
        TEXT("ShaProbeTextureNode"));
    RunTexturePathCase(
        TEXT("MaterialNodeTexture"),
        NodeTexture,
        TEXT("node.Texture"),
        [](
            const TSharedPtr<FJsonObject>& Parsed,
            FString& OutPath,
            bool& bOutHasSha)
        {
            const auto Nodes = Parsed->GetArrayField(TEXT("nodes"));
            if (Nodes.IsEmpty())
                return false;
            const auto Properties = Nodes[0]->AsObject()->GetObjectField(TEXT("properties"));
            bOutHasSha = Properties->HasField(TEXT("TextureSha256"))
                || Properties->HasField(TEXT("TextureAssetSha256"));
            return Properties->TryGetStringField(TEXT("Texture"), OutPath);
        });

    Result->SetStringField(TEXT("resolvedMaterialFunction"), ExpectedFunctionObject);
    Result->SetStringField(TEXT("resolvedTexture"), ExpectedTextureObject);
    Result->SetStringField(
        TEXT("scope"),
        TEXT("Production NormalizeDraftText with saved MaterialFunction and Texture2D assets. Material-function SHA fields are tested missing/wrong/correct in v2 and v3; texture fields are tested for short-name resolution and absence of a SHA branch."));
    return Finish();
}
#endif
