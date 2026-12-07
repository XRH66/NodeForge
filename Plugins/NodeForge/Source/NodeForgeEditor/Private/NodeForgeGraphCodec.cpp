#include "NodeForgeGraphCodec.h"
#include "NodeForgeAssetDefinitions.h"
#include "NodeForgeGraphDiff.h"
#include "NodeForgePrototype.h"
#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace NodeForgeGraphCodec
{
namespace
{
using namespace NodeForgeAssetDefinitions;
using EContext = NodeForgeNodeDefinitions::EContext;
using FValues = TArray<FValue>;
bool Exact(const FString& A, const FString& B) { return A.Equals(B, ESearchCase::CaseSensitive); }
bool Fail(FString& Error, const FString& Text) { Error = TEXT("GraphCodec: ") + Text; return false; }
FObject Object(const FValue& Value) { return Value && Value->Type == EJson::Object ? Value->AsObject() : nullptr; }
FObject Child(const FObject& Input, const TCHAR* Name) { return Input ? Object(Input->TryGetField(Name)) : nullptr; }
bool Shape(const FObject& Input, EFields Group, FString& Error)
{
    if (!Input) return Fail(Error, TEXT("expected object"));
    return FieldsValid(Input->Values, Group, Error);
}
FObject MapObject(const FValueMap& Map) { auto Result = MakeShared<FJsonObject>(); Result->Values = Map; return Result; }
FObject MaterialSettings(const FMaterialDefinition& Material)
{
    return EncodeMaterialSettings(Material);
}
bool Binding(FNodeDescription& Node, const FObject& Source, int32 Version, FString& Error)
{
    const EBindingKind Required = BindingKind(Node.Class);
    if (Required == EBindingKind::None) return !Source->HasField(TEXT("binding")) || Fail(Error, TEXT("ordinary node cannot have binding"));
    Node.Binding.Kind = Required;
    if (Version == 3)
    {
        const auto B = Child(Source, TEXT("binding"));
        const EFields FieldsGroup = Required == EBindingKind::Member ? EFields::MemberBinding : Required == EBindingKind::MaterialFunction ? EFields::MaterialFunctionBinding : EFields::FunctionBinding;
        if (!Shape(B, FieldsGroup, Error) || !Node.Properties.IsEmpty()) return Fail(Error, TEXT("bound node requires its closed binding and empty properties"));
        const FString Kind = BindingName(Required);
        if (!Exact(B->GetStringField(TEXT("kind")), Kind)) return Fail(Error, TEXT("binding kind does not match node class"));
        if (Required == EBindingKind::Member) Node.Binding.Name = B->GetStringField(TEXT("name"));
        else if (Required == EBindingKind::MaterialFunction) { Node.Binding.Path = B->GetStringField(TEXT("path")); Node.Binding.AssetSha256 = B->GetStringField(TEXT("assetSha256")); }
        else { Node.Binding.Owner = B->GetStringField(TEXT("owner")); Node.Binding.Member = B->GetStringField(TEXT("member")); }
    }
    else
    {
        const auto P = Child(Source, TEXT("properties"));
        const TCHAR* First = Required == EBindingKind::Member ? TEXT("variable") : Required == EBindingKind::MaterialFunction ? TEXT("MaterialFunction") : TEXT("owner");
        const TCHAR* Second = Required == EBindingKind::MaterialFunction ? TEXT("FunctionAssetSha256") : TEXT("member");
        const EFields Group = Required == EBindingKind::Member ? EFields::MemberPropertiesV2 : Required == EBindingKind::MaterialFunction ? EFields::MaterialFunctionPropertiesV2 : EFields::FunctionPropertiesV2;
        if (!Shape(P, Group, Error)) return false;
        if (Required == EBindingKind::Member) Node.Binding.Name = P->GetStringField(First);
        else if (Required == EBindingKind::MaterialFunction) { Node.Binding.Path = P->GetStringField(First); Node.Binding.AssetSha256 = P->GetStringField(Second); }
        else { Node.Binding.Owner = P->GetStringField(First); Node.Binding.Member = P->GetStringField(Second); }
        Node.Properties.Empty();
    }
    if (Required == EBindingKind::Member && !Identifier(Node.Binding.Name, true)) return Fail(Error, TEXT("invalid member binding name"));
    if (Required == EBindingKind::MaterialFunction && !Sha256(Node.Binding.AssetSha256)) return Fail(Error, TEXT("function binding SHA must be lowercase SHA256"));
    return true;
}
bool Graph(const FObject& Input, const FString& AssetType, int32 Version, const NodeForgeNodeDefinitions::FCapabilities& Capabilities,
    FGraphDefinition& Out, FString& Error, EContext Context)
{
    if (Version == 3 && !Shape(Input, EFields::Graph, Error)) return false;
    const bool Material = Exact(AssetType, TEXT("Material"));
    const auto& Definition = *NodeForgeAssetDefinitions::AssetType(AssetType);
    Out.Id = Definition.GraphId; Out.Kind = Definition.GraphKind;
    if (Version == 3 && (!Exact(Input->GetStringField(TEXT("id")), Out.Id) || !Exact(Input->GetStringField(TEXT("kind")), Out.Kind))) return Fail(Error, TEXT("only the fixed single graph is supported"));
    const FValues& Nodes = Input->GetArrayField(TEXT("nodes")); const FValues& Edges = Input->GetArrayField(TEXT("edges"));
    if (Nodes.Num() < 1 || Nodes.Num() > Definition.MaximumNodes || Edges.Num() < Definition.MinimumEdges || Edges.Num() > Definition.MaximumEdges) return Fail(Error, TEXT("graph exceeds its existing node/edge bounds"));
    TSet<FString> Ids;
    for (const auto& Item : Nodes)
    {
        const auto Source = Object(Item);
        if (!Shape(Source, Version == 3 ? EFields::NodeV3 : EFields::NodeV2, Error)) return false;
        FNodeDescription Node; Node.Id = Source->GetStringField(TEXT("id")); Node.Class = Source->GetStringField(TEXT("class"));
        if (!Identifier(Node.Id) || Ids.Contains(Node.Id)) return Fail(Error, TEXT("invalid or duplicate node id"));
        Ids.Add(Node.Id); Node.Properties = Child(Source, TEXT("properties"))->Values;
        if (Material)
        {
            const auto* Spec = NodeForgeNodeDefinitions::Material(Node.Class);
            if (!Spec || Capabilities.MaterialRevision < Spec->MinimumRevision || Spec->Admission == NodeForgeNodeDefinitions::EAdmission::Rejected
                || (Spec->Admission != NodeForgeNodeDefinitions::EAdmission::Admitted && Context != EContext::NativeCatalogProbe)) return Fail(Error, TEXT("material class unavailable in catalog"));
        }
        else
        {
            const auto* Spec = NodeForgeNodeDefinitions::Special(Node.Class);
            if (!Spec || Capabilities.BlueprintRevision < Spec->MinimumRevision) return Fail(Error, TEXT("Unsupported blueprint node class or archived capability"));
        }
        if (!Binding(Node, Source, Version, Error)) return false;
        if (!Material && Node.Binding.Kind == EBindingKind::Function)
        {
            const auto* Function = NodeForgeNodeDefinitions::Function(Node.Binding.Owner,Node.Binding.Member);
            if(!Function || Capabilities.BlueprintRevision<Function->MinimumRevision || Function->Admission==NodeForgeNodeDefinitions::EAdmission::Rejected
                || (Function->Admission!=NodeForgeNodeDefinitions::EAdmission::Admitted && Context!=EContext::NativeCatalogProbe))
                return Fail(Error,TEXT("function binding unavailable in catalog"));
        }
        if (!Material && !NodePropertiesValid(Node.Class, Node.Properties, Error)) return Fail(Error, TEXT("invalid native blueprint configuration"));
        Node.DefaultsPresent = Source->HasField(TEXT("defaults"));
        if (Node.DefaultsPresent) Node.Defaults = Child(Source, TEXT("defaults"))->Values;
        for (const auto& Default : Node.Defaults)
        {
            if (Default.Key.IsEmpty() || Default.Key.Len() > 128 || !ScalarValue(Default.Value)) return Fail(Error, TEXT("invalid pin default"));
            if (!Material && ((Value(EValueKind::Vector, Default.Value) && Capabilities.BlueprintRevision < 1)
                || (Value(EValueKind::Rotator, Default.Value) && Capabilities.BlueprintRevision < 6))) return Fail(Error, TEXT("pin default unavailable in archived catalog"));
        }
        if (Source->HasField(TEXT("position")))
        {
            FIntPoint Coordinates;
            if (!Position(Source->TryGetField(TEXT("position")), AssetType, Coordinates)) return Fail(Error, TEXT("invalid native position range"));
            Node.Position = Coordinates;
        }
        Out.Nodes.Add(MoveTemp(Node));
    }
    for (const auto& Item : Edges)
    {
        const auto Source = Object(Item); if (!Shape(Source, EFields::Edge, Error)) return false;
        FEdgeDescription Edge{Source->GetStringField(TEXT("from")), Source->GetStringField(TEXT("output")), Source->GetStringField(TEXT("to")), Source->GetStringField(TEXT("input"))};
        if (!Ids.Contains(Edge.From) || (!Ids.Contains(Edge.To) && !(Material && Exact(Edge.To, TEXT("Material"))))
            || Edge.From == Edge.To || Edge.Output.IsEmpty() || Edge.Input.IsEmpty() || Edge.Output.Len() > 128 || Edge.Input.Len() > 128) return Fail(Error, TEXT("invalid edge endpoint"));
        Out.Edges.Add(MoveTemp(Edge));
    }
    return true;
}
FObject EncodeBinding(const FNodeBinding& Binding)
{
    auto Result = MakeShared<FJsonObject>();
    if (Binding.Kind == EBindingKind::Member) { Result->SetStringField(TEXT("kind"), TEXT("Member")); Result->SetStringField(TEXT("name"), Binding.Name); }
    else if (Binding.Kind == EBindingKind::MaterialFunction) { Result->SetStringField(TEXT("kind"), TEXT("MaterialFunction")); Result->SetStringField(TEXT("path"), Binding.Path); Result->SetStringField(TEXT("assetSha256"), Binding.AssetSha256); }
    else { Result->SetStringField(TEXT("kind"), BindingName(Binding.Kind)); Result->SetStringField(TEXT("owner"), Binding.Owner); Result->SetStringField(TEXT("member"), Binding.Member); }
    return Result;
}
FObject EncodeGraph(const FGraphDefinition& Graph, int32 Version)
{
    auto Result = MakeShared<FJsonObject>(); FValues Nodes, Edges;
    if (Version == 3) { Result->SetStringField(TEXT("id"), Graph.Id); Result->SetStringField(TEXT("kind"), Graph.Kind); }
    for (const auto& Node : Graph.Nodes)
    {
        auto N = MakeShared<FJsonObject>(); N->SetStringField(TEXT("id"), Node.Id); N->SetStringField(TEXT("class"), Node.Class);
        auto Properties = MapObject(Node.Properties);
        if (Node.Binding.Kind != EBindingKind::None)
        {
            if (Version == 3) N->SetObjectField(TEXT("binding"), EncodeBinding(Node.Binding));
            else if (Node.Binding.Kind == EBindingKind::Member) Properties->SetStringField(TEXT("variable"), Node.Binding.Name);
            else if (Node.Binding.Kind == EBindingKind::MaterialFunction) { Properties->SetStringField(TEXT("MaterialFunction"), Node.Binding.Path); Properties->SetStringField(TEXT("FunctionAssetSha256"), Node.Binding.AssetSha256); }
            else { Properties->SetStringField(TEXT("owner"), Node.Binding.Owner); Properties->SetStringField(TEXT("member"), Node.Binding.Member); }
        }
        N->SetObjectField(TEXT("properties"), Properties);
        if (Node.DefaultsPresent) N->SetObjectField(TEXT("defaults"), MapObject(Node.Defaults));
        if (Node.Position.IsSet()) N->SetArrayField(TEXT("position"), {MakeShared<FJsonValueNumber>(Node.Position->X), MakeShared<FJsonValueNumber>(Node.Position->Y)});
        Nodes.Add(MakeShared<FJsonValueObject>(N));
    }
    for (const auto& Edge : Graph.Edges)
    {
        auto E = MakeShared<FJsonObject>(); E->SetStringField(TEXT("from"), Edge.From); E->SetStringField(TEXT("output"), Edge.Output);
        E->SetStringField(TEXT("to"), Edge.To); E->SetStringField(TEXT("input"), Edge.Input); Edges.Add(MakeShared<FJsonValueObject>(E));
    }
    Result->SetArrayField(TEXT("nodes"), Nodes); Result->SetArrayField(TEXT("edges"), Edges); return Result;
}
}
bool Decode(const FObject& Input, FGraphDocument& Output, FString& Error, EContext Context)
{
    Output = FGraphDocument();
    Error.Reset();
    if (!Input || !Input->HasTypedField<EJson::Number>(TEXT("version"))) return Fail(Error, TEXT("missing graph version"));
    const double Version = Input->GetNumberField(TEXT("version"));
    if (Version != 2 && Version != 3) return Fail(Error, TEXT("modern graph version must be 2 or 3"));
    Output.WireVersion = static_cast<int32>(Version);
    if (!Shape(Input, Version == 3 ? EFields::RootV3 : EFields::RootV2, Error) || !Exact(Input->GetStringField(TEXT("format")), TEXT("NodeForgeGraph"))) return Fail(Error, TEXT("unsupported graph format or root fields"));
    Output.RequestId = Input->GetStringField(TEXT("requestId")); Output.CatalogDigest = Input->GetStringField(TEXT("catalogDigest"));
    if (!Identifier(Output.RequestId) || !Sha256(Output.CatalogDigest)) return Fail(Error, TEXT("invalid request identity"));
    const auto Capabilities = NodeForgeNodeDefinitions::Capabilities(Output.CatalogDigest, Context);
    if (!Capabilities.IsKnown() || !NodeForgeNodeDefinitions::AllowsGraphVersion(Output.CatalogDigest, Output.WireVersion, Context)) return Fail(Error, TEXT("catalog does not support this wire version"));
    FObject Asset, Settings; FString AssetType;
    if (Version == 3)
    {
        const auto Target = Child(Input, TEXT("target")); Asset = Child(Input, TEXT("asset"));
        if (!Shape(Target, EFields::Target, Error) || !Asset || !Asset->HasTypedField<EJson::String>(TEXT("type"))) return Fail(Error, TEXT("invalid target/asset"));
        Output.Target = Target->GetStringField(TEXT("assetPath")); AssetType = Asset->GetStringField(TEXT("type"));
    }
    else { Output.Target = Input->GetStringField(TEXT("assetPath")); AssetType = Input->GetStringField(TEXT("assetType")); Settings = Child(Input, TEXT("settings")); }
    if (!NodeForgePrototype::ValidateTargetPath(Output.Target, Error)) return false;
    if (Exact(AssetType, TEXT("Material")))
    {
        if (Version == 3) { if (!Shape(Asset, EFields::MaterialAsset, Error)) return false; Settings = Child(Asset, TEXT("settings")); }
        if (!Shape(Settings, EFields::MaterialSettings, Error)) return false;
        FMaterialDefinition Material; Material.Domain = Settings->GetStringField(TEXT("domain")); Material.Blend = Settings->GetStringField(TEXT("blend"));
        Material.Shading = Settings->GetStringField(TEXT("shading")); Material.TwoSided = Settings->GetBoolField(TEXT("twoSided"));
        if (Settings->HasField(TEXT("lighting"))) Material.Lighting = Settings->GetStringField(TEXT("lighting"));
        if (Settings->HasField(TEXT("refractionMethod"))) Material.RefractionMethod = Settings->GetStringField(TEXT("refractionMethod"));
        for(const auto& Option:MaterialOptions()) if(Settings->HasField(Option.Name))
        {
            if(!Option.Required && Capabilities.MaterialRevision<7) return Fail(Error,TEXT("material setting unavailable in archived catalog: ")+Option.Name);
            SetMaterialOption(Material,Option.Id,Settings->TryGetField(Option.Name));
        }
        if(Material.Blend==TEXT("Masked") && Capabilities.MaterialRevision<7) return Fail(Error,TEXT("Masked unavailable in archived catalog"));
        if (!MaterialSettingsValid(Material)) return Fail(Error, TEXT("unsupported material settings: Masked requires clip0..1; negative emissive requires Unlit; ClearCoat requires Opaque/Masked; IOR refraction requires Translucent DefaultLit with lighting"));
        Output.Asset.Set<FMaterialDefinition>(MoveTemp(Material));
    }
    else if (Exact(AssetType, TEXT("Blueprint")))
    {
        FBlueprintDefinition Blueprint; const FValues* Variables;
        if (Version == 3)
        {
            if (!Shape(Asset, EFields::BlueprintAsset, Error) || !Shape(Child(Asset, TEXT("parent")), EFields::BlueprintParent, Error) || !Shape(Child(Asset, TEXT("members")), EFields::Members, Error)) return false;
            Blueprint.ParentClass = Child(Asset, TEXT("parent"))->GetStringField(TEXT("class")); Variables = &Child(Asset, TEXT("members"))->GetArrayField(TEXT("variables"));
        }
        else { if (!Shape(Settings, EFields::BlueprintSettingsV2, Error)) return false; Blueprint.ParentClass = Settings->GetStringField(TEXT("parentClass")); Variables = &Settings->GetArrayField(TEXT("variables")); }
        if (!Exact(Blueprint.ParentClass, TEXT("/Script/Engine.Actor")) || Variables->Num() > MaxVariables) return Fail(Error, TEXT("only Actor parent and up to 64 variables are supported"));
        TSet<FName> Names;
        for (const auto& Item : *Variables)
        {
            const auto Variable = Object(Item); if (!Shape(Variable, Version == 3 ? EFields::VariableV3 : EFields::VariableV2, Error)) return false;
            FMemberDescription Member; Member.Name = Variable->GetStringField(TEXT("name")); FString Type;
            if (Version == 3) { const auto T = Child(Variable, TEXT("type")); if (!Shape(T, EFields::ValueType, Error) || !Exact(T->GetStringField(TEXT("kind")), TEXT("Value"))) return Fail(Error, TEXT("variable type must be Value/name")); Type = T->GetStringField(TEXT("name")); }
            else Type = Variable->GetStringField(TEXT("type"));
            Member.Default = Variable->TryGetField(TEXT("default"));
            if (!Identifier(Member.Name, true) || Names.Contains(FName(*Member.Name)) || !TypeFromName(Type, Member.Type.Kind)
                || Capabilities.BlueprintRevision < NodeForgeNodeDefinitions::MemberMinimumRevision(Type) || !Value(Member.Type.Kind, Member.Default)) return Fail(Error, TEXT("invalid variable name/type/default or archived capability"));
            if(Variable->HasField(TEXT("attributes")))
            {
                const auto Attributes=Child(Variable,TEXT("attributes"));
                if(Capabilities.BlueprintRevision<12) return Fail(Error,TEXT("member attributes unavailable in archived catalog"));
                if(!Shape(Attributes,EFields::MemberAttributes,Error)) return false;
                FMemberAttributes A;A.InstanceEditable=Attributes->GetBoolField(TEXT("instanceEditable"));A.Category=Attributes->GetStringField(TEXT("category"));A.Tooltip=Attributes->GetStringField(TEXT("tooltip"));
                if(!MemberAttributesValid(A)) return Fail(Error,TEXT("invalid member category/tooltip Unicode length, whitespace, segment or NUL"));
                Member.Attributes=MoveTemp(A);
            }
            Names.Add(FName(*Member.Name)); Blueprint.Variables.Add(MoveTemp(Member));
        }
        Output.Asset.Set<FBlueprintDefinition>(MoveTemp(Blueprint));
    }
    else if (Exact(AssetType, TEXT("MaterialInstance")))
    {
        if (!Capabilities.AllowsMaterialInstance) return Fail(Error, TEXT("instance unavailable in catalog"));
        FInstanceDefinition Instance;
        if (Version == 3)
        {
            if (!Shape(Asset, EFields::InstanceAsset, Error) || !Shape(Child(Asset, TEXT("parent")), EFields::InstanceParent, Error) || !Shape(Child(Asset, TEXT("parameters")), EFields::Parameters, Error)) return false;
            const auto Parent = Child(Asset, TEXT("parent")); const auto Parameters = Child(Asset, TEXT("parameters"));
            Instance.ParentPath = Parent->GetStringField(TEXT("path")); Instance.ParentAssetSha256 = Parent->GetStringField(TEXT("assetSha256"));
            Instance.Scalars = Child(Parameters, TEXT("scalar"))->Values; Instance.Vectors = Child(Parameters, TEXT("vector"))->Values; Instance.Textures = Child(Parameters, TEXT("texture"))->Values;
        }
        else
        {
            if (!Shape(Settings, EFields::InstanceSettingsV2, Error)) return false;
            Instance.ParentPath = Settings->GetStringField(TEXT("parent")); Instance.ParentAssetSha256 = Settings->GetStringField(TEXT("parentAssetSha256"));
            Instance.Scalars = Child(Settings, TEXT("scalarParameters"))->Values; Instance.Vectors = Child(Settings, TEXT("vectorParameters"))->Values; Instance.Textures = Child(Settings, TEXT("textureParameters"))->Values;
        }
        if (!Sha256(Instance.ParentAssetSha256) || Instance.Scalars.Num() + Instance.Vectors.Num() + Instance.Textures.Num() > MaxInstanceOverrides) return Fail(Error, TEXT("invalid parent SHA or instance override bound"));
        for (const auto& Pair : Instance.Scalars) { double N = 0; if (!Number(Pair.Value, N, 1000000.0)) return Fail(Error, TEXT("invalid scalar override")); }
        for (const auto& Pair : Instance.Vectors) if (!Value(EValueKind::LinearColor, Pair.Value)) return Fail(Error, TEXT("invalid vector override"));
        for (const auto& Pair : Instance.Textures) if (!Pair.Value || Pair.Value->Type != EJson::String) return Fail(Error, TEXT("invalid texture override"));
        Output.Asset.Set<FInstanceDefinition>(MoveTemp(Instance));
    }
    else return Fail(Error, TEXT("unsupported exact asset type"));
    if (Version == 3)
    {
        const FValues& Graphs = Input->GetArrayField(TEXT("graphs"));
        if (Graphs.Num() != NodeForgeAssetDefinitions::AssetType(AssetType)->GraphCount) return Fail(Error, TEXT("unsupported graph count"));
        if (Graphs.Num()) { FGraphDefinition G; if (!Graph(Object(Graphs[0]), AssetType, 3, Capabilities, G, Error, Context)) return false; Output.Graphs.Add(MoveTemp(G)); }
    }
    else if (AssetType == TEXT("MaterialInstance")) { if (!Input->GetArrayField(TEXT("nodes")).IsEmpty() || !Input->GetArrayField(TEXT("edges")).IsEmpty()) return Fail(Error, TEXT("instance must have no graph")); }
    else { FGraphDefinition G; if (!Graph(Input, AssetType, 2, Capabilities, G, Error, Context)) return false; Output.Graphs.Add(MoveTemp(G)); }
    return true;
}
bool DecodeText(const FString& Text, FGraphDocument& Output, FString& Error, EContext Context)
{
    Output=FGraphDocument();Error.Reset();
    const FTCHARToUTF8 Bytes(*Text);
    if (Bytes.Length() < 1 || Bytes.Length() > MaxInputUtf8Bytes || Text[0] == 0xfeff) return Fail(Error, TEXT("invalid UTF8 input size/BOM"));
    for (TCHAR Character : Text) if (Character == 0) return Fail(Error, TEXT("NUL is forbidden"));
    auto Reader = TJsonReaderFactory<>::Create(Text); EJsonNotation Notation; TArray<TSet<FString>> Keys; TArray<bool> Objects;
    while (Reader->ReadNext(Notation))
    {
        if (Notation == EJsonNotation::ObjectEnd || Notation == EJsonNotation::ArrayEnd) { if (Keys.Num()) { Keys.Pop(); Objects.Pop(); } continue; }
        if (Objects.Num() && Objects.Last()) { const FString Key = Reader->GetIdentifier(); if (Keys.Last().Contains(Key)) return Fail(Error, TEXT("duplicate JSON key")); Keys.Last().Add(Key); }
        if (Notation == EJsonNotation::ObjectStart || Notation == EJsonNotation::ArrayStart) { if (Keys.Num() >= MaxJsonDepth) return Fail(Error, TEXT("JSON nesting exceeds 32 levels")); Keys.AddDefaulted(); Objects.Add(Notation == EJsonNotation::ObjectStart); }
    }
    FObject Input;
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Input) || !Decode(Input, Output, Error, Context)) return Error.IsEmpty() ? Fail(Error, TEXT("malformed JSON")) : false;
    Output.RawText = Text; Output.RawInputSha256 = NodeForgePrototype::TextSha256(Text); return true;
}
FObject Encode(const FGraphDocument& Document, int32 Version)
{
    check(Version == 2 || Version == 3);
    auto Result = MakeShared<FJsonObject>(); Result->SetStringField(TEXT("format"), TEXT("NodeForgeGraph")); Result->SetNumberField(TEXT("version"), Version);
    Result->SetStringField(TEXT("requestId"), Document.RequestId); Result->SetStringField(TEXT("catalogDigest"), Document.CatalogDigest);
    auto Asset = MakeShared<FJsonObject>(); FObject Settings = MakeShared<FJsonObject>(); Asset->SetStringField(TEXT("type"), Document.AssetType());
    if (const auto* Material = Document.Asset.TryGet<FMaterialDefinition>()) { Settings = MaterialSettings(*Material); Asset->SetObjectField(TEXT("settings"), Settings); }
    else if (const auto* Blueprint = Document.Asset.TryGet<FBlueprintDefinition>())
    {
        auto Parent = MakeShared<FJsonObject>(); Parent->SetStringField(TEXT("class"), Blueprint->ParentClass); Asset->SetObjectField(TEXT("parent"), Parent);
        FValues Variables;
        for (const auto& Variable : Blueprint->Variables)
        {
            auto V = MakeShared<FJsonObject>(); V->SetStringField(TEXT("name"), Variable.Name); V->SetField(TEXT("default"), Variable.Default);
            if (Version == 3) { auto T = MakeShared<FJsonObject>(); T->SetStringField(TEXT("kind"), TEXT("Value")); T->SetStringField(TEXT("name"), TypeName(Variable.Type.Kind)); V->SetObjectField(TEXT("type"), T); }
            else V->SetStringField(TEXT("type"), TypeName(Variable.Type.Kind));
            if(Variable.Attributes.IsSet()) V->SetObjectField(TEXT("attributes"),EncodeMemberAttributes(Variable.Attributes.GetValue()));
            Variables.Add(MakeShared<FJsonValueObject>(V));
        }
        auto Members = MakeShared<FJsonObject>(); Members->SetArrayField(TEXT("variables"), Variables); Asset->SetObjectField(TEXT("members"), Members);
        Settings->SetStringField(TEXT("parentClass"), Blueprint->ParentClass); Settings->SetArrayField(TEXT("variables"), Variables);
    }
    else if (const auto* Instance = Document.Asset.TryGet<FInstanceDefinition>())
    {
        auto Parent = MakeShared<FJsonObject>(); Parent->SetStringField(TEXT("path"), Instance->ParentPath); Parent->SetStringField(TEXT("assetSha256"), Instance->ParentAssetSha256); Asset->SetObjectField(TEXT("parent"), Parent);
        auto Parameters = MakeShared<FJsonObject>(); Parameters->SetObjectField(TEXT("scalar"), MapObject(Instance->Scalars)); Parameters->SetObjectField(TEXT("vector"), MapObject(Instance->Vectors)); Parameters->SetObjectField(TEXT("texture"), MapObject(Instance->Textures)); Asset->SetObjectField(TEXT("parameters"), Parameters);
        Settings->SetStringField(TEXT("parent"), Instance->ParentPath); Settings->SetStringField(TEXT("parentAssetSha256"), Instance->ParentAssetSha256);
        Settings->SetObjectField(TEXT("scalarParameters"), MapObject(Instance->Scalars)); Settings->SetObjectField(TEXT("vectorParameters"), MapObject(Instance->Vectors)); Settings->SetObjectField(TEXT("textureParameters"), MapObject(Instance->Textures));
    }
    if (Version == 3)
    {
        auto Target = MakeShared<FJsonObject>(); Target->SetStringField(TEXT("assetPath"), Document.Target); Result->SetObjectField(TEXT("target"), Target); Result->SetObjectField(TEXT("asset"), Asset);
        FValues Graphs; for (const auto& Graph : Document.Graphs) Graphs.Add(MakeShared<FJsonValueObject>(EncodeGraph(Graph, 3))); Result->SetArrayField(TEXT("graphs"), Graphs);
    }
    else
    {
        Result->SetStringField(TEXT("assetType"), Document.AssetType()); Result->SetStringField(TEXT("assetPath"), Document.Target); Result->SetObjectField(TEXT("settings"), Settings);
        if (Document.Graphs.Num()) { const auto Graph = EncodeGraph(Document.Graphs[0], 2); Result->SetArrayField(TEXT("nodes"), Graph->GetArrayField(TEXT("nodes"))); Result->SetArrayField(TEXT("edges"), Graph->GetArrayField(TEXT("edges"))); }
        else { Result->SetArrayField(TEXT("nodes"), {}); Result->SetArrayField(TEXT("edges"), {}); }
    }
    return Result;
}
bool EncodeText(const FGraphDocument& Document, int32 Version, FString& Text, FString& Error)
{
    Text.Reset();Error.Reset();
    if (Version != 2 && Version != 3) return Fail(Error, TEXT("formatVersion must be 2 or 3"));
    Text.Reset(); const auto Writer = TJsonWriterFactory<>::Create(&Text);
    if (!FJsonSerializer::Serialize(Encode(Document, Version).ToSharedRef(), Writer)) return Fail(Error, TEXT("graph serialization failed"));
    const FTCHARToUTF8 Bytes(*Text); return Bytes.Length() <= MaxInputUtf8Bytes || Fail(Error, TEXT("complete export exceeds graph limit"));
}
bool EqualOriginal(const FGraphDocument& A, const FGraphDocument& B)
{
    // Projection is only a comparison representation. Neither production nor
    // provenance hashes consume it; array order/default presence stay explicit.
    return NodeForgeGraphDiff::EqualValue(MakeShared<FJsonValueObject>(Encode(A, 3)), MakeShared<FJsonValueObject>(Encode(B, 3)));
}
bool NormalizeDraftText(const FString& RawText, const FString& DefaultDirectory, const FString& CurrentCatalogDigest,
    FString& OutNormalizedText, TArray<FString>& OutChanges)
{
    OutNormalizedText = RawText;
    OutChanges.Reset();
    FString CleanText = RawText.TrimStartAndEnd();
    if (CleanText.IsEmpty()) return false;
    if (CleanText.StartsWith(TEXT("```")))
    {
        int32 FirstNewline = INDEX_NONE;
        if (CleanText.FindChar(TEXT('\n'), FirstNewline))
        {
            CleanText.RightChopInline(FirstNewline + 1);
            CleanText.TrimStartAndEndInline();
            if (CleanText.EndsWith(TEXT("```")))
            {
                CleanText.LeftChopInline(3);
                CleanText.TrimStartAndEndInline();
            }
            OutChanges.AddUnique(TEXT("去除代码块标记"));
        }
    }
    FObject Root;
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(CleanText), Root) || !Root.IsValid())
        return false;
    FString Format;
    if (Root->TryGetStringField(TEXT("format"), Format) && Exact(Format, TEXT("NodeForgePrototype")))
        return false;
    if (!Exact(Format, TEXT("NodeForgeGraph")))
    {
        Root->SetStringField(TEXT("format"), TEXT("NodeForgeGraph"));
        OutChanges.AddUnique(TEXT("format"));
    }
    int32 Version = 2;
    if (Root->HasTypedField<EJson::Number>(TEXT("version")))
    {
        const double V = Root->GetNumberField(TEXT("version"));
        if (V == 3.0) Version = 3;
        else if (V != 2.0)
        {
            Version = (Root->HasField(TEXT("graphs")) || Root->HasField(TEXT("asset"))) ? 3 : 2;
            Root->SetNumberField(TEXT("version"), Version);
            OutChanges.AddUnique(TEXT("version"));
        }
    }
    else
    {
        Version = (Root->HasField(TEXT("graphs")) || Root->HasField(TEXT("asset"))) ? 3 : 2;
        Root->SetNumberField(TEXT("version"), Version);
        OutChanges.AddUnique(TEXT("version"));
    }

    if (!CurrentCatalogDigest.IsEmpty())
    {
        FString ExistingDigest;
        const bool bHasDigest = Root->TryGetStringField(TEXT("catalogDigest"), ExistingDigest);
        const bool bValidKnownDigest = bHasDigest && (Exact(ExistingDigest, CurrentCatalogDigest)
            || (Sha256(ExistingDigest) && NodeForgeNodeDefinitions::Capabilities(ExistingDigest).IsKnown()));
        if (!bValidKnownDigest)
        {
            Root->SetStringField(TEXT("catalogDigest"), CurrentCatalogDigest);
            OutChanges.AddUnique(TEXT("catalogDigest"));
        }
    }

    FString AssetType;
    FObject AssetObj = Version == 3 ? Child(Root, TEXT("asset")) : nullptr;
    if (Version == 3)
    {
        if (!AssetObj) { AssetObj = MakeShared<FJsonObject>(); Root->SetObjectField(TEXT("asset"), AssetObj); }
        if (!AssetObj->TryGetStringField(TEXT("type"), AssetType) && Root->TryGetStringField(TEXT("assetType"), AssetType))
        {
            Root->RemoveField(TEXT("assetType"));
            OutChanges.AddUnique(TEXT("asset.type"));
        }
    }
    else
    {
        Root->TryGetStringField(TEXT("assetType"), AssetType);
    }

    if (AssetType.Equals(TEXT("Material"), ESearchCase::IgnoreCase)) AssetType = TEXT("Material");
    else if (AssetType.Equals(TEXT("Blueprint"), ESearchCase::IgnoreCase)) AssetType = TEXT("Blueprint");
    else if (AssetType.Equals(TEXT("MaterialInstance"), ESearchCase::IgnoreCase)
        || AssetType.Equals(TEXT("MaterialInstanceConstant"), ESearchCase::IgnoreCase)
        || AssetType.Equals(TEXT("MI"), ESearchCase::IgnoreCase)) AssetType = TEXT("MaterialInstance");
    else
    {
        bool bLooksBlueprint = false, bLooksInstance = false;
        const FObject SettingsProbe = Version == 3 ? Child(AssetObj, TEXT("settings")) : Child(Root, TEXT("settings"));
        if (SettingsProbe)
        {
            if (SettingsProbe->HasField(TEXT("parentClass")) || SettingsProbe->HasField(TEXT("variables"))) bLooksBlueprint = true;
            if (SettingsProbe->HasField(TEXT("parent")) || SettingsProbe->HasField(TEXT("scalarParameters"))
                || SettingsProbe->HasField(TEXT("vectorParameters")) || SettingsProbe->HasField(TEXT("textureParameters"))) bLooksInstance = true;
        }
        const TArray<FValue>* ProbeNodes = nullptr;
        if (Version == 2 && Root->TryGetArrayField(TEXT("nodes"), ProbeNodes) && ProbeNodes)
        {
            for (const auto& Item : *ProbeNodes)
            {
                FString C;
                if (const FObject N = Object(Item); N && N->TryGetStringField(TEXT("class"), C))
                    if (C.Contains(TEXT("K2Node")) || C.Contains(TEXT("Blueprint"))) { bLooksBlueprint = true; break; }
            }
        }
        AssetType = bLooksBlueprint ? TEXT("Blueprint") : bLooksInstance ? TEXT("MaterialInstance") : TEXT("Material");
        OutChanges.AddUnique(TEXT("assetType"));
    }
    if (Version == 3)
    {
        FString PrevType;
        if (!AssetObj->TryGetStringField(TEXT("type"), PrevType) || !Exact(PrevType, AssetType))
        {
            AssetObj->SetStringField(TEXT("type"), AssetType);
            OutChanges.AddUnique(TEXT("asset.type"));
        }
    }
    else
    {
        FString PrevType;
        if (!Root->TryGetStringField(TEXT("assetType"), PrevType) || !Exact(PrevType, AssetType))
        {
            Root->SetStringField(TEXT("assetType"), AssetType);
            OutChanges.AddUnique(TEXT("assetType"));
        }
    }

    auto EnsureMaterialSettings = [&](FObject& S)
    {
        if (!S->HasTypedField<EJson::String>(TEXT("domain"))) { S->SetStringField(TEXT("domain"), TEXT("Surface")); OutChanges.AddUnique(TEXT("settings.domain")); }
        if (!S->HasTypedField<EJson::String>(TEXT("blend"))) { S->SetStringField(TEXT("blend"), TEXT("Opaque")); OutChanges.AddUnique(TEXT("settings.blend")); }
        if (!S->HasTypedField<EJson::String>(TEXT("shading"))) { S->SetStringField(TEXT("shading"), TEXT("DefaultLit")); OutChanges.AddUnique(TEXT("settings.shading")); }
        if (!S->HasTypedField<EJson::Boolean>(TEXT("twoSided"))) { S->SetBoolField(TEXT("twoSided"), false); OutChanges.AddUnique(TEXT("settings.twoSided")); }
        if (S->GetStringField(TEXT("blend")) == TEXT("Masked") && !S->HasTypedField<EJson::Number>(TEXT("opacityMaskClipValue")))
        { S->SetNumberField(TEXT("opacityMaskClipValue"), 0.3333); OutChanges.AddUnique(TEXT("settings.opacityMaskClipValue")); }
    };
    auto ShaChange = [](const TCHAR* Label,const FString& Existing,const FString& Resolved)
    {
        return Existing.IsEmpty()?FString(Label):FString::Printf(TEXT("%s 已按磁盘文件改写（原 %s… → %s…）"),Label,*Existing.Left(8),*Resolved.Left(8));
    };

    if (Version == 2)
    {
        FObject S = Child(Root, TEXT("settings"));
        if (!S) { S = MakeShared<FJsonObject>(); Root->SetObjectField(TEXT("settings"), S); OutChanges.AddUnique(TEXT("settings")); }
        if (AssetType == TEXT("Material")) EnsureMaterialSettings(S);
        else if (AssetType == TEXT("Blueprint"))
        {
            FString PC;
            if (!S->TryGetStringField(TEXT("parentClass"), PC) || PC.IsEmpty() || PC.Equals(TEXT("Actor"), ESearchCase::IgnoreCase) || PC.Equals(TEXT("AActor"), ESearchCase::IgnoreCase))
            { S->SetStringField(TEXT("parentClass"), TEXT("/Script/Engine.Actor")); OutChanges.AddUnique(TEXT("settings.parentClass")); }
            if (!S->HasTypedField<EJson::Array>(TEXT("variables")))
            { S->SetArrayField(TEXT("variables"), {}); OutChanges.AddUnique(TEXT("settings.variables")); }
        }
        else if (AssetType == TEXT("MaterialInstance"))
        {
            for (const TCHAR* Group : {TEXT("scalarParameters"), TEXT("vectorParameters"), TEXT("textureParameters")})
                if (!S->HasTypedField<EJson::Object>(Group)) { S->SetObjectField(Group, MakeShared<FJsonObject>()); OutChanges.AddUnique(Group); }
            FString RawParent, ResolvedParent, ResolvedSha, ExistingSha;
            if (S->TryGetStringField(TEXT("parent"), RawParent) && !RawParent.IsEmpty()
                && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawParent, DefaultDirectory, TEXT("Material"), ResolvedParent, ResolvedSha))
            {
                if (!Exact(RawParent, ResolvedParent))
                {
                    S->SetStringField(TEXT("parent"), ResolvedParent);
                    OutChanges.AddUnique(TEXT("settings.parent"));
                }
                if (!S->TryGetStringField(TEXT("parentAssetSha256"), ExistingSha) || !Exact(ExistingSha, ResolvedSha))
                {
                    S->SetStringField(TEXT("parentAssetSha256"), ResolvedSha);
                    OutChanges.AddUnique(ShaChange(TEXT("settings.parentAssetSha256"),ExistingSha,ResolvedSha));
                }
            }
            if (FObject TexMap = Child(S, TEXT("textureParameters")))
            {
                for (auto& Pair : TexMap->Values)
                {
                    FString RawTex, ResTex, ResSha;
                    if (Pair.Value && Pair.Value->Type == EJson::String && Pair.Value->TryGetString(RawTex) && !RawTex.IsEmpty()
                        && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawTex, DefaultDirectory, TEXT("Texture2D"), ResTex, ResSha)
                        && !Exact(RawTex, ResTex))
                    {
                        Pair.Value = MakeShared<FJsonValueString>(ResTex);
                        OutChanges.AddUnique(TEXT("settings.textureParameters"));
                    }
                }
            }
        }
    }
    else
    {
        if (AssetType == TEXT("Material"))
        {
            FObject S = Child(AssetObj, TEXT("settings"));
            if (!S) { S = MakeShared<FJsonObject>(); AssetObj->SetObjectField(TEXT("settings"), S); OutChanges.AddUnique(TEXT("asset.settings")); }
            EnsureMaterialSettings(S);
        }
        else if (AssetType == TEXT("Blueprint"))
        {
            FObject Parent = Child(AssetObj, TEXT("parent"));
            if (!Parent) { Parent = MakeShared<FJsonObject>(); AssetObj->SetObjectField(TEXT("parent"), Parent); }
            FString PC;
            if (!Parent->TryGetStringField(TEXT("class"), PC) || PC.IsEmpty() || PC.Equals(TEXT("Actor"), ESearchCase::IgnoreCase) || PC.Equals(TEXT("AActor"), ESearchCase::IgnoreCase))
            { Parent->SetStringField(TEXT("class"), TEXT("/Script/Engine.Actor")); OutChanges.AddUnique(TEXT("asset.parent.class")); }
            FObject Members = Child(AssetObj, TEXT("members"));
            if (!Members) { Members = MakeShared<FJsonObject>(); AssetObj->SetObjectField(TEXT("members"), Members); }
            if (!Members->HasTypedField<EJson::Array>(TEXT("variables")))
            { Members->SetArrayField(TEXT("variables"), {}); OutChanges.AddUnique(TEXT("asset.members.variables")); }
        }
        else if (AssetType == TEXT("MaterialInstance"))
        {
            FObject Parent = Child(AssetObj, TEXT("parent"));
            if (!Parent) { Parent = MakeShared<FJsonObject>(); AssetObj->SetObjectField(TEXT("parent"), Parent); }
            FString RawParent, ResolvedParent, ResolvedSha, ExistingSha;
            if (Parent->TryGetStringField(TEXT("path"), RawParent) && !RawParent.IsEmpty()
                && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawParent, DefaultDirectory, TEXT("Material"), ResolvedParent, ResolvedSha))
            {
                if (!Exact(RawParent, ResolvedParent))
                {
                    Parent->SetStringField(TEXT("path"), ResolvedParent);
                    OutChanges.AddUnique(TEXT("asset.parent.path"));
                }
                if (!Parent->TryGetStringField(TEXT("assetSha256"), ExistingSha) || !Exact(ExistingSha, ResolvedSha))
                {
                    Parent->SetStringField(TEXT("assetSha256"), ResolvedSha);
                    OutChanges.AddUnique(ShaChange(TEXT("asset.parent.assetSha256"),ExistingSha,ResolvedSha));
                }
            }
            FObject Params = Child(AssetObj, TEXT("parameters"));
            if (!Params) { Params = MakeShared<FJsonObject>(); AssetObj->SetObjectField(TEXT("parameters"), Params); }
            for (const TCHAR* Group : {TEXT("scalar"), TEXT("vector"), TEXT("texture")})
                if (!Params->HasTypedField<EJson::Object>(Group)) { Params->SetObjectField(Group, MakeShared<FJsonObject>()); OutChanges.AddUnique(Group); }
            if (FObject TexMap = Child(Params, TEXT("texture")))
            {
                for (auto& Pair : TexMap->Values)
                {
                    FString RawTex, ResTex, ResSha;
                    if (Pair.Value && Pair.Value->Type == EJson::String && Pair.Value->TryGetString(RawTex) && !RawTex.IsEmpty()
                        && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawTex, DefaultDirectory, TEXT("Texture2D"), ResTex, ResSha)
                        && !Exact(RawTex, ResTex))
                    {
                        Pair.Value = MakeShared<FJsonValueString>(ResTex);
                        OutChanges.AddUnique(TEXT("asset.parameters.texture"));
                    }
                }
            }
        }
    }

    auto NormalizeGraphContainer = [&](const FObject& Container)
    {
        if (!Container) return;
        if (!Container->HasTypedField<EJson::Array>(TEXT("nodes")))
        { Container->SetArrayField(TEXT("nodes"), {}); OutChanges.AddUnique(TEXT("nodes")); }
        if (!Container->HasTypedField<EJson::Array>(TEXT("edges")))
        { Container->SetArrayField(TEXT("edges"), {}); OutChanges.AddUnique(TEXT("edges")); }
        const TArray<FValue>& Nodes = Container->GetArrayField(TEXT("nodes"));
        for (const auto& Item : Nodes)
        {
            FObject N = Object(Item);
            if (!N) continue;
            if (!N->HasTypedField<EJson::Object>(TEXT("properties")))
            {
                auto Props = MakeShared<FJsonObject>();
                if (Version == 2)
                {
                    if (N->HasTypedField<EJson::String>(TEXT("owner")) && N->HasTypedField<EJson::String>(TEXT("member")))
                    {
                        Props->SetStringField(TEXT("owner"), N->GetStringField(TEXT("owner")));
                        Props->SetStringField(TEXT("member"), N->GetStringField(TEXT("member")));
                        N->RemoveField(TEXT("owner")); N->RemoveField(TEXT("member"));
                    }
                    else if (N->HasTypedField<EJson::String>(TEXT("variable")))
                    {
                        Props->SetStringField(TEXT("variable"), N->GetStringField(TEXT("variable")));
                        N->RemoveField(TEXT("variable"));
                    }
                }
                N->SetObjectField(TEXT("properties"), Props);
                OutChanges.AddUnique(TEXT("node.properties"));
            }
            FString NodeClass;
            if (N->TryGetStringField(TEXT("class"), NodeClass) && !NodeClass.StartsWith(TEXT("/Script/")))
            {
                if (AssetType == TEXT("Material"))
                {
                    const FString Cand1 = TEXT("/Script/Engine.MaterialExpression") + NodeClass;
                    const FString Cand2 = TEXT("/Script/Engine.") + NodeClass;
                    for (const auto& Spec : NodeForgeNodeDefinitions::Materials())
                    {
                        if (Spec.Class.Equals(Cand1, ESearchCase::IgnoreCase) || Spec.Class.Equals(Cand2, ESearchCase::IgnoreCase))
                        {
                            N->SetStringField(TEXT("class"), Spec.Class);
                            OutChanges.AddUnique(TEXT("node.class"));
                            break;
                        }
                    }
                }
                else if (AssetType == TEXT("Blueprint"))
                {
                    FString Resolved;
                    if (NodeClass.Equals(TEXT("Event"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_Event"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_Event");
                    else if (NodeClass.Equals(TEXT("CallFunction"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_CallFunction"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_CallFunction");
                    else if (NodeClass.Equals(TEXT("Branch"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("IfThenElse"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_IfThenElse"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_IfThenElse");
                    else if (NodeClass.Equals(TEXT("Sequence"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("ExecutionSequence"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_ExecutionSequence"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_ExecutionSequence");
                    else if (NodeClass.Equals(TEXT("VariableGet"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_VariableGet"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_VariableGet");
                    else if (NodeClass.Equals(TEXT("VariableSet"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_VariableSet"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_VariableSet");
                    else if (NodeClass.Equals(TEXT("SwitchInteger"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_SwitchInteger"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_SwitchInteger");
                    else if (NodeClass.Equals(TEXT("SwitchName"), ESearchCase::IgnoreCase) || NodeClass.Equals(TEXT("K2Node_SwitchName"), ESearchCase::IgnoreCase))
                        Resolved = TEXT("/Script/BlueprintGraph.K2Node_SwitchName");
                    if (!Resolved.IsEmpty())
                    {
                        N->SetStringField(TEXT("class"), Resolved);
                        OutChanges.AddUnique(TEXT("node.class"));
                    }
                }
            }
            if (AssetType == TEXT("Material"))
            {
                FObject Props = Child(N, TEXT("properties"));
                if (Props)
                {
                    FString RawTex, ResTex, ResTexSha;
                    if (Props->TryGetStringField(TEXT("Texture"), RawTex) && !RawTex.IsEmpty()
                        && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawTex, DefaultDirectory, TEXT("Texture2D"), ResTex, ResTexSha)
                        && !Exact(RawTex, ResTex))
                    {
                        Props->SetStringField(TEXT("Texture"), ResTex);
                        OutChanges.AddUnique(TEXT("node.Texture"));
                    }
                    FString RawFunc, ResFunc, ResFuncSha, ExistingFuncSha;
                    if (Version == 2 && Props->TryGetStringField(TEXT("MaterialFunction"), RawFunc) && !RawFunc.IsEmpty()
                        && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawFunc, DefaultDirectory, TEXT("MaterialFunction"), ResFunc, ResFuncSha))
                    {
                        if (!Exact(RawFunc, ResFunc))
                        {
                            Props->SetStringField(TEXT("MaterialFunction"), ResFunc);
                            OutChanges.AddUnique(TEXT("node.MaterialFunction"));
                        }
                        if (!Props->TryGetStringField(TEXT("FunctionAssetSha256"), ExistingFuncSha) || !Exact(ExistingFuncSha, ResFuncSha))
                        {
                            Props->SetStringField(TEXT("FunctionAssetSha256"), ResFuncSha);
                            OutChanges.AddUnique(ShaChange(TEXT("node.FunctionAssetSha256"),ExistingFuncSha,ResFuncSha));
                        }
                    }
                }
                if (Version == 3)
                {
                    if (FObject B = Child(N, TEXT("binding")))
                    {
                        FString Kind, RawFunc, ResFunc, ResFuncSha, ExistingFuncSha;
                        if (B->TryGetStringField(TEXT("kind"), Kind) && Exact(Kind, TEXT("MaterialFunction"))
                            && B->TryGetStringField(TEXT("path"), RawFunc) && !RawFunc.IsEmpty()
                            && NodeForgePrototype::ResolveAssetObjectPathAndSha256(RawFunc, DefaultDirectory, TEXT("MaterialFunction"), ResFunc, ResFuncSha))
                        {
                            if (!Exact(RawFunc, ResFunc))
                            {
                                B->SetStringField(TEXT("path"), ResFunc);
                                OutChanges.AddUnique(TEXT("node.binding.path"));
                            }
                            if (!B->TryGetStringField(TEXT("assetSha256"), ExistingFuncSha) || !Exact(ExistingFuncSha, ResFuncSha))
                            {
                                B->SetStringField(TEXT("assetSha256"), ResFuncSha);
                                OutChanges.AddUnique(ShaChange(TEXT("node.binding.assetSha256"),ExistingFuncSha,ResFuncSha));
                            }
                        }
                    }
                }
            }
        }
    };

    if (Version == 2) NormalizeGraphContainer(Root);
    else if (Root->HasTypedField<EJson::Array>(TEXT("graphs")))
    {
        const auto& Graphs = Root->GetArrayField(TEXT("graphs"));
        if (Graphs.Num() > 0) NormalizeGraphContainer(Object(Graphs[0]));
    }

    FString RawPath, ParentMaterialPath;
    if (Version == 3)
    {
        FObject TargetObj = Child(Root, TEXT("target"));
        if (!TargetObj) { TargetObj = MakeShared<FJsonObject>(); Root->SetObjectField(TEXT("target"), TargetObj); }
        if (!TargetObj->TryGetStringField(TEXT("assetPath"), RawPath) && Root->TryGetStringField(TEXT("assetPath"), RawPath))
            Root->RemoveField(TEXT("assetPath"));
        if (AssetType == TEXT("MaterialInstance"))
            if (const FObject P = Child(AssetObj, TEXT("parent"))) P->TryGetStringField(TEXT("path"), ParentMaterialPath);
    }
    else
    {
        Root->TryGetStringField(TEXT("assetPath"), RawPath);
        if (AssetType == TEXT("MaterialInstance"))
            if (const FObject S = Child(Root, TEXT("settings"))) S->TryGetStringField(TEXT("parent"), ParentMaterialPath);
    }

    const FString ClassifiedPath = NodeForgePrototype::ClassifyTargetPath(DefaultDirectory, AssetType, RawPath, ParentMaterialPath);
    if (!Exact(ClassifiedPath, RawPath))
    {
        if (Version == 3) Child(Root, TEXT("target"))->SetStringField(TEXT("assetPath"), ClassifiedPath);
        else Root->SetStringField(TEXT("assetPath"), ClassifiedPath);
        OutChanges.AddUnique(FString::Printf(TEXT("assetPath (%s)"), *ClassifiedPath));
    }

    FString ExistingReqId;
    Root->TryGetStringField(TEXT("requestId"), ExistingReqId);
    const bool bReqIdUsed = !ExistingReqId.IsEmpty()
        && IFileManager::Get().FileExists(*(FPaths::ProjectSavedDir() / TEXT("NodeForge/Requests") / (ExistingReqId + TEXT(".json"))));
    const bool bReqIdInvalidOrGeneric = ExistingReqId.IsEmpty()
        || !Identifier(ExistingReqId)
        || ExistingReqId.Len() >= 32
        || ExistingReqId.Equals(TEXT("auto"), ESearchCase::IgnoreCase)
        || ExistingReqId.Equals(TEXT("request1"), ESearchCase::IgnoreCase)
        || ExistingReqId.Equals(TEXT("req1"), ESearchCase::IgnoreCase)
        || ExistingReqId.Equals(TEXT("test"), ESearchCase::IgnoreCase);
    if (bReqIdInvalidOrGeneric || bReqIdUsed)
    {
        const FString NewReqId = NodeForgePrototype::NextReadableRequestId(ClassifiedPath, bReqIdUsed ? FString() : ExistingReqId);
        if (!Exact(NewReqId, ExistingReqId))
        {
            Root->SetStringField(TEXT("requestId"), NewReqId);
            OutChanges.AddUnique(FString::Printf(TEXT("requestId (%s)"), *NewReqId));
        }
    }

    if (OutChanges.IsEmpty()) return false;
    FString Serialized;
    if (!FJsonSerializer::Serialize(Root.ToSharedRef(), TJsonWriterFactory<>::Create(&Serialized))
        || FTCHARToUTF8(*Serialized).Length() > MaxInputUtf8Bytes)
        return false;
    OutNormalizedText = MoveTemp(Serialized);
    return true;
}
}
