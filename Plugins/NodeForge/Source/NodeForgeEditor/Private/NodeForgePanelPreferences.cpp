#include "NodeForgePanelPreferences.h"
#include "NodeForgeEditorControlChannel.h"
#include "NodeForgeInstallation.h"
#include "NodeForgePrototype.h"
#include "Interfaces/IPluginManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/SecureHash.h"
#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
#include "Misc/AutomationTest.h"
#endif

namespace
{
FString SettingsPath() { return NodeForgeInstallation::StateDirectory() / TEXT("Settings/Panel.json"); }
FString IconPath(const TArray<uint8>& Bytes)
{
    FSHAHash Hash;FSHA1::HashBuffer(Bytes.GetData(),Bytes.Num(),Hash.Hash);
    return FPaths::ConvertRelativePathToFull(NodeForgeInstallation::StateDirectory()/TEXT("Settings/ClientIcons")/(Hash.ToString()+TEXT(".png")));
}
TSharedRef<FJsonObject> Json(const FNodeForgePanelPreferences& Value)
{
    auto Out=MakeShared<FJsonObject>(); Out->SetStringField(TEXT("format"),TEXT("NodeForgePanelPreferences1"));
    Out->SetStringField(TEXT("directory"),Value.Directory); Out->SetStringField(TEXT("client"),Value.Client);
    TArray<TSharedPtr<FJsonValue>> Clients;
    for(const auto& C:Value.CustomClients)
    {
        auto Item=MakeShared<FJsonObject>(); Item->SetStringField(TEXT("id"),C.Id); Item->SetStringField(TEXT("name"),C.Name);
        Item->SetStringField(TEXT("description"),C.Description); Item->SetStringField(TEXT("icon"),C.PendingIconPng.IsEmpty()?C.IconPath:IconPath(C.PendingIconPng));
        if(C.bAiSelfReported)Item->SetStringField(TEXT("source"),TEXT("aiSelfReported"));
        Clients.Add(MakeShared<FJsonValueObject>(Item));
    }
    Out->SetArrayField(TEXT("clients"),Clients); return Out;
}
}
TArray<FNodeForgeClientDefinition> FNodeForgePanelPreferences::Clients() const
{
    const auto Plugin=IPluginManager::Get().FindPlugin(TEXT("NodeForge"));
    const FString Resources=Plugin ? Plugin->GetBaseDir()/TEXT("Resources/Ui") : FString();
    TArray<FNodeForgeClientDefinition> Result={
        {TEXT("deepseek"),TEXT("DeepSeek"),TEXT("DeepSeek Harness"),Resources/TEXT("DeepSeek.png")},
        {TEXT("codex"),TEXT("Codex"),TEXT("OpenAI Codex"),Resources/TEXT("CodexOpenAi.png")},
        {TEXT("claude"),TEXT("Claude"),TEXT("Claude Code / Desktop"),Resources/TEXT("Claude.png")}};
    Result.Append(CustomClients); return Result;
}
bool FNodeForgePanelPreferences::Validate(FString& Error) const
{
    Error.Empty();
    FString Trimmed=Directory.TrimStartAndEnd();
    if(Trimmed!=Directory||!NodeForgePrototype::ValidateTargetPath(NodeForgePrototype::NormalizeDirectoryPath(Directory)/TEXT("MExample"),Error))
        {Error=TEXT("默认目录不符合当前生成目标规则：")+Error;return false;}
    if(CustomClients.Num()>32){Error=TEXT("自定义客户端已达 32 项上限，请先删除不再使用的条目后再添加。");return false;}
    for(const auto& C:CustomClients)
    {
        FGuid Id;const FString IconRoot=FPaths::ConvertRelativePathToFull(NodeForgeInstallation::StateDirectory()/TEXT("Settings/ClientIcons"));
        if(!C.Id.StartsWith(TEXT("custom-"))||!FGuid::ParseExact(C.Id.Mid(7),EGuidFormats::Digits,Id)
            ||(!C.IconPath.IsEmpty()&&(FPaths::IsRelative(C.IconPath)||!FPaths::IsUnderDirectory(C.IconPath,IconRoot)||FPaths::GetExtension(C.IconPath)!=TEXT("png"))))
            {Error=TEXT("客户端图标必须来自本工程应用后的图像；原设置保持。");return false;}
    }
    TSet<FString> Ids,Names;
    for(const auto& C:Clients())
    {
        if(C.Id.IsEmpty()||C.Name.IsEmpty()||C.Name!=C.Name.TrimStartAndEnd()||C.Name.Len()>40||C.Description.Len()>256
            ||Ids.Contains(C.Id)||Names.Contains(C.Name.ToLower()))
            {Error=TEXT("客户端名称为空、重复或过长。");return false;}
        Ids.Add(C.Id);Names.Add(C.Name.ToLower());
    }
    if(!Ids.Contains(Client)){Error=TEXT("请选择实际存在的客户端。");return false;}
    return true;
}
bool FNodeForgePanelPreferences::Load(FString& Error)
{
    Error.Empty(); const FString Path=SettingsPath();
    if(!IFileManager::Get().FileExists(*Path))return true;
    if(IFileManager::Get().FileSize(*Path)>65536){Error=TEXT("设置文件超限；原文件保留。");return false;}
    FString Text,Format;TSharedPtr<FJsonObject> Object;const TArray<TSharedPtr<FJsonValue>>* Values=nullptr;
    FNodeForgePanelPreferences Loaded;
    if(!FFileHelper::LoadFileToString(Text,*Path)||!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Object)||!Object
        ||!Object->TryGetStringField(TEXT("format"),Format)||Format!=TEXT("NodeForgePanelPreferences1")
        ||!Object->TryGetStringField(TEXT("directory"),Loaded.Directory)||!Object->TryGetStringField(TEXT("client"),Loaded.Client)
        ||!Object->TryGetArrayField(TEXT("clients"),Values)||Values->Num()>32)
        {Error=TEXT("设置文件无法读取；原文件保留，未覆盖。");return false;}
    for(const auto& Item:*Values)
    {
        const TSharedPtr<FJsonObject>* C=nullptr;FNodeForgeClientDefinition LoadedClient;
        if(!Item->TryGetObject(C)||!C||!(*C)->TryGetStringField(TEXT("id"),LoadedClient.Id)||!(*C)->TryGetStringField(TEXT("name"),LoadedClient.Name)
            ||!(*C)->TryGetStringField(TEXT("description"),LoadedClient.Description)||!(*C)->TryGetStringField(TEXT("icon"),LoadedClient.IconPath))
            {Error=TEXT("客户端设置格式有误；原文件保留。");return false;}
        FString Source;
        if((*C)->TryGetStringField(TEXT("source"),Source)&&Source==TEXT("aiSelfReported"))LoadedClient.bAiSelfReported=true;
        Loaded.CustomClients.Add(MoveTemp(LoadedClient));
    }
    Loaded.Directory = NodeForgePrototype::NormalizeDirectoryPath(Loaded.Directory);
    if (Loaded.Directory == TEXT("/Game/NodeForgeTests")) Loaded.Directory = TEXT("/Game/NodeForge");
    if(!Loaded.Validate(Error))return false;*this=MoveTemp(Loaded);return true;
}
bool FNodeForgePanelPreferences::Save(FString& Error)
{
    Directory = NodeForgePrototype::NormalizeDirectoryPath(Directory);
    if(!Validate(Error))return false;
    auto Saved=*this;
    for(auto& C:Saved.CustomClients)if(!C.PendingIconPng.IsEmpty())
    {
        C.IconPath=IconPath(C.PendingIconPng);
        TArray<uint8> Existing;
        if(IFileManager::Get().FileExists(*C.IconPath))
        {if(!FFileHelper::LoadFileToArray(Existing,*C.IconPath)||Existing!=C.PendingIconPng){Error=TEXT("已有图标字节冲突；设置未提交。");return false;}}
        else
        {
            IFileManager::Get().MakeDirectory(*FPaths::GetPath(C.IconPath),true);
            if(!FFileHelper::SaveArrayToFile(C.PendingIconPng,*C.IconPath)){Error=TEXT("图标保存失败；设置未提交。");return false;}
        }
        C.PendingIconPng.Empty();
    }
    const FString Path=SettingsPath(),Temporary=Path+TEXT(".")+FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".tmp");
    if(!NodeForgePrototype::WriteJson(Json(Saved),Temporary)||!IFileManager::Get().Move(*Path,*Temporary,true,true))
        {Error=TEXT("设置未保存；保留原设置和当前草稿。");return false;}
    *this=MoveTemp(Saved);return true;
}
bool FNodeForgePanelPreferences::Equals(const FNodeForgePanelPreferences& Other) const
{
    FString A,B;FJsonSerializer::Serialize(Json(*this),TJsonWriterFactory<>::Create(&A));
    FJsonSerializer::Serialize(Json(Other),TJsonWriterFactory<>::Create(&B));return A==B;
}
FString FNodeForgePanelPreferences::ResolveClientIdForName(const FString& RawName) const
{
    const FString Trimmed=RawName.TrimStartAndEnd();
    if(Trimmed.IsEmpty())return FString();
    const FString PresetId=FNodeForgeEditorControlChannel::MatchPresetClientId(Trimmed);
    if(!PresetId.IsEmpty())return PresetId;
    for(const auto& C:CustomClients)
        if(FNodeForgeEditorControlChannel::MatchesClientName(Trimmed,C.Name))return C.Id;
    return FString();
}
bool FNodeForgePanelPreferences::EnsureAiSelfReportedClient(const FString& RawName,const FString& RawVersion,FString& OutClientId,bool& bOutAdded,FString& OutError)
{
    OutClientId.Empty();bOutAdded=false;OutError.Empty();
    FString Name=RawName.TrimStartAndEnd();
    if(Name.IsEmpty()){OutError=TEXT("客户端上报名称为空，未加入自定义列表。");return false;}
    FString ExistingId=ResolveClientIdForName(Name);
    if(!ExistingId.IsEmpty()){OutClientId=ExistingId;return true;}
    if(Name.Len()>40)
    {
        Name=Name.Left(40).TrimEnd();
        ExistingId=ResolveClientIdForName(Name);
        if(!ExistingId.IsEmpty()){OutClientId=ExistingId;return true;}
    }
    if(CustomClients.Num()>=32)
    {
        OutError=TEXT("自定义客户端已达 32 项上限，请在设置 → AI 客户端中删除不再使用的条目后再接入新客户端。");
        return false;
    }
    const FString Version=RawVersion.TrimStartAndEnd().Left(60);
    FNodeForgeClientDefinition Added;
    Added.Id=TEXT("custom-")+FGuid::NewGuid().ToString(EGuidFormats::Digits);
    Added.Name=Name;
    Added.Description=Version.IsEmpty()?TEXT("AI 自报"):FString::Printf(TEXT("AI 自报 · %s"),*Version);
    Added.bAiSelfReported=true;
    auto Candidate=*this;
    Candidate.CustomClients.Add(Added);
    if(!Candidate.Validate(OutError))return false;
    *this=MoveTemp(Candidate);
    OutClientId=Added.Id;bOutAdded=true;
    return true;
}
bool FNodeForgePanelPreferences::UpdateCustomClient(const FString& ClientId,const FString& NewName,const FString& NewDescription,const TArray<uint8>& NewPendingIconPng,bool bReplaceIcon,FString& OutError)
{
    OutError.Empty();
    if(!ClientId.StartsWith(TEXT("custom-"))){OutError=TEXT("仅自定义客户端支持编辑。");return false;}
    auto Candidate=*this;
    FNodeForgeClientDefinition* Target=Candidate.CustomClients.FindByPredicate([&](const FNodeForgeClientDefinition& C){return C.Id==ClientId;});
    if(!Target){OutError=TEXT("未找到要编辑的自定义客户端。");return false;}
    Target->Name=NewName.TrimStartAndEnd();
    const FString TrimmedDesc=NewDescription.TrimStartAndEnd();
    Target->Description=TrimmedDesc.IsEmpty()?(Target->bAiSelfReported?TEXT("AI 自报"):TEXT("自定义客户端")):TrimmedDesc;
    if(bReplaceIcon)
    {
        Target->IconPath.Empty();
        Target->PendingIconPng=NewPendingIconPng;
    }
    if(!Candidate.Validate(OutError))return false;
    *this=MoveTemp(Candidate);
    return true;
}
bool FNodeForgePanelPreferences::RemoveCustomClient(const FString& ClientId,FString& OutError)
{
    OutError.Empty();
    if(!ClientId.StartsWith(TEXT("custom-"))){OutError=TEXT("预设客户端不可删除。");return false;}
    auto Candidate=*this;
    const int32 Removed=Candidate.CustomClients.RemoveAll([&](const FNodeForgeClientDefinition& C){return C.Id==ClientId;});
    if(Removed<=0){OutError=TEXT("未找到要删除的自定义客户端。");return false;}
    if(Candidate.Client==ClientId)Candidate.Client=TEXT("codex");
    if(!Candidate.Validate(OutError))return false;
    *this=MoveTemp(Candidate);
    return true;
}
void FNodeForgeClientSelectionSync::LockManualSelection(const FString& ClientId)
{
    bManualSelectionLocked=true;
    LockedTargetId=ClientId;
}
void FNodeForgeClientSelectionSync::UnlockManualSelection()
{
    bManualSelectionLocked=false;
    LockedTargetId.Empty();
}
bool FNodeForgeClientSelectionSync::HasObservedStateChanged(const TArray<FNodeForgeObservedClient>& Observed) const
{
    TMap<FString,uint64> Current;
    for(const auto& Item:Observed)
    {
        if(Item.Id.IsEmpty()||Item.Name.TrimStartAndEnd().IsEmpty())continue;
        uint64& Seq=Current.FindOrAdd(Item.Id);
        Seq=FMath::Max(Seq,Item.ConnectedSeq);
    }
    if(Current.Num()!=PreviousObserved.Num())return true;
    for(const auto& Pair:Current)
    {
        const auto* Prev=PreviousObserved.Find(Pair.Key);
        if(!Prev||Prev->ConnectedSeq!=Pair.Value)return true;
    }
    return false;
}
bool FNodeForgeClientSelectionSync::ApplyObservedClients(const TArray<FNodeForgeObservedClient>& Observed,FNodeForgePanelPreferences& InOutPreferences,bool& bOutChanged,FString& OutNotice)
{
    bOutChanged=false;OutNotice.Empty();
    TMap<FString,FNodeForgeObservedClient> CurrentById;
    for(const auto& Item:Observed)
    {
        if(Item.Id.IsEmpty()||Item.Name.TrimStartAndEnd().IsEmpty())continue;
        if(auto* Existing=CurrentById.Find(Item.Id))
        {
            if(Item.ConnectedSeq>Existing->ConnectedSeq)*Existing=Item;
        }
        else CurrentById.Add(Item.Id,Item);
    }
    if(bManualSelectionLocked)
    {
        bool bLockedClientDisconnected=false;
        for(const auto& Prev:PreviousObserved)
        {
            if(!CurrentById.Contains(Prev.Key))
            {
                if(LockedTargetId.IsEmpty())bLockedClientDisconnected=true;
                else if(InOutPreferences.ResolveClientIdForName(Prev.Value.Name)==LockedTargetId)bLockedClientDisconnected=true;
            }
        }
        const bool bAllDisconnected=PreviousObserved.Num()>0&&CurrentById.Num()==0;
        if(bLockedClientDisconnected||bAllDisconnected)
        {
            bManualSelectionLocked=false;
            LockedTargetId.Empty();
        }
    }
    TArray<FNodeForgeObservedClient> NewClients;
    for(const auto& Pair:CurrentById)if(Pair.Value.ConnectedSeq>LastHandledConnectSeq)NewClients.Add(Pair.Value);
    NewClients.Sort([](const FNodeForgeObservedClient& A,const FNodeForgeObservedClient& B){return A.ConnectedSeq<B.ConnectedSeq;});
    FString LatestResolvedId;
    uint64 MaxSeq=LastHandledConnectSeq;
    for(const auto& NewClient:NewClients)
    {
        MaxSeq=FMath::Max(MaxSeq,NewClient.ConnectedSeq);
        FString ResolvedId,Error;bool bAdded=false;
        if(InOutPreferences.EnsureAiSelfReportedClient(NewClient.Name,NewClient.Version,ResolvedId,bAdded,Error))
        {
            if(bAdded)bOutChanged=true;
            LatestResolvedId=ResolvedId;
        }
        else if(!Error.IsEmpty()&&LastLimitWarningName!=NewClient.Name)
        {
            LastLimitWarningName=NewClient.Name;
            OutNotice=Error;
        }
    }
    if(!LatestResolvedId.IsEmpty()&&!bManualSelectionLocked&&InOutPreferences.Client!=LatestResolvedId)
    {
        InOutPreferences.Client=LatestResolvedId;
        bOutChanged=true;
    }
    LastHandledConnectSeq=MaxSeq;
    PreviousObserved=MoveTemp(CurrentById);
    return true;
}

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FNodeForgeClientSelectionAndCustomClientsTest,"NodeForge.Control.ClientSelectionAndCustomClients",
    EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FNodeForgeClientSelectionAndCustomClientsTest::RunTest(const FString&)
{
    FNodeForgePanelPreferences Prefs;
    FNodeForgeClientSelectionSync Sync;
    bool bChanged=false;FString Notice,Error;

    // 1. Unlocked handshake auto-switches to connecting preset client
    Sync.ApplyObservedClients({{TEXT("id1"),TEXT("claude-code"),TEXT("2.1.0"),1}},Prefs,bChanged,Notice);
    TestTrue(TEXT("UnlockedHandshakeAutoSwitchesToClaude"),bChanged&&Prefs.Client==TEXT("claude")&&Prefs.CustomClients.Num()==0);

    // 2. Simultaneous / multi-client connect picks most recent ConnectedSeq
    Sync.ApplyObservedClients({{TEXT("id1"),TEXT("claude-code"),TEXT("2.1.0"),1},{TEXT("id2"),TEXT("deepseek-harness"),TEXT("0.9.5"),2}},Prefs,bChanged,Notice);
    TestTrue(TEXT("MultiClientPicksMostRecent"),bChanged&&Prefs.Client==TEXT("deepseek"));

    // 3. Manual lock prevents subsequent handshake from stealing selection, while still auto-registering AI self-reported client
    Sync.LockManualSelection(TEXT("codex"));
    Prefs.Client=TEXT("codex");
    Sync.ApplyObservedClients({{TEXT("id1"),TEXT("claude-code"),TEXT("2.1.0"),1},{TEXT("id2"),TEXT("deepseek-harness"),TEXT("0.9.5"),2},{TEXT("id3"),TEXT("MyCustomBot"),TEXT("1.0.0"),3}},Prefs,bChanged,Notice);
    TestTrue(TEXT("LockedHandshakeDoesNotStealSelection"),Prefs.Client==TEXT("codex")&&Sync.IsManuallyLocked());
    TestTrue(TEXT("AiSelfReportAutoRegisteredWhileLocked"),bChanged&&Prefs.CustomClients.Num()==1&&Prefs.CustomClients[0].Name==TEXT("MyCustomBot")&&Prefs.CustomClients[0].bAiSelfReported&&Prefs.CustomClients[0].Description.Contains(TEXT("AI 自报")));
    const FString CustomBotId=Prefs.CustomClients[0].Id;

    // 4. Deduplication by case-insensitive name
    Sync.ApplyObservedClients({{TEXT("id1"),TEXT("claude-code"),TEXT("2.1.0"),1},{TEXT("id2"),TEXT("deepseek-harness"),TEXT("0.9.5"),2},{TEXT("id3"),TEXT("MyCustomBot"),TEXT("1.0.0"),3},{TEXT("id4"),TEXT("mycustombot"),TEXT("1.0.1"),4}},Prefs,bChanged,Notice);
    TestEqual(TEXT("AiSelfReportDeduplicatedByName"),Prefs.CustomClients.Num(),1);
    TestEqual(TEXT("StillLockedToCodex"),Prefs.Client,FString(TEXT("codex")));

    // 5. Disconnect does not steal selection, and disconnecting all releases manual lock
    Sync.ApplyObservedClients({},Prefs,bChanged,Notice);
    TestEqual(TEXT("DisconnectDoesNotStealSelection"),Prefs.Client,FString(TEXT("codex")));
    TestFalse(TEXT("ManualLockReleasedAfterDisconnect"),Sync.IsManuallyLocked());

    // 6. After unlock via disconnect, next new handshake auto-switches to custom self-reported client
    Sync.ApplyObservedClients({{TEXT("id5"),TEXT("MyCustomBot"),TEXT("1.0.2"),5}},Prefs,bChanged,Notice);
    TestTrue(TEXT("PostDisconnectHandshakeAutoSwitchesToCustom"),bChanged&&Prefs.Client==CustomBotId);

    // 7. Edit / rename / duplicate rejection / delete custom client
    TestTrue(TEXT("UpdateCustomClientRename"),Prefs.UpdateCustomClient(CustomBotId,TEXT("RenamedBot"),TEXT("已编辑说明"),{},false,Error));
    TestEqual(TEXT("UpdatedNameMatches"),Prefs.CustomClients[0].Name,FString(TEXT("RenamedBot")));
    TestFalse(TEXT("DuplicatePresetRenameRejected"),Prefs.UpdateCustomClient(CustomBotId,TEXT("Codex"),TEXT("dup"),{},false,Error));
    TestTrue(TEXT("RemoveSelectedCustomClientFallsBackToCodex"),Prefs.RemoveCustomClient(CustomBotId,Error)&&Prefs.CustomClients.Num()==0&&Prefs.Client==TEXT("codex"));
    TestFalse(TEXT("RemovePresetClientRejected"),Prefs.RemoveCustomClient(TEXT("codex"),Error));

    // 8. 32-item limit gives cleanup guidance and frees slot after deletion
    for(int32 I=0;I<32;++I)
    {
        FString AddedId;bool bAdded=false;
        TestTrue(TEXT("FillCustomClientUpTo32"),Prefs.EnsureAiSelfReportedClient(FString::Printf(TEXT("Agent%02d"),I),TEXT("1.0"),AddedId,bAdded,Error)&&bAdded);
    }
    FString OverflowId;bool bOverflowAdded=false;
    TestFalse(TEXT("33rdClientRejectedAtLimit"),Prefs.EnsureAiSelfReportedClient(TEXT("AgentOverflow"),TEXT("1.0"),OverflowId,bOverflowAdded,Error));
    TestTrue(TEXT("LimitErrorContainsCleanupGuidance"),Error.Contains(TEXT("32 项上限"))&&Error.Contains(TEXT("删除")));
    TestTrue(TEXT("DeleteOneFreesSlot"),Prefs.RemoveCustomClient(Prefs.CustomClients[0].Id,Error)&&Prefs.EnsureAiSelfReportedClient(TEXT("AgentOverflow"),TEXT("1.0"),OverflowId,bOverflowAdded,Error)&&bOverflowAdded);

    return !HasAnyErrors();
}
#endif
