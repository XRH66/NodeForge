// Two affected production buttons, inside the one explicitly prepared B3 Editor.
#include "NodeForgePanel.h"
#include "NodeForgePrototype.h"
#include "NodeForgeEditorControlService.h"
#include "NodeForgeEditorControlProtocol.h"
#include "NodeForgeResourceSource.h"
#include "NodeForgeTestPaths.h"
#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "HAL/PlatformProcess.h"
#include "Modules/ModuleManager.h"
#include "Materials/Material.h"
#include "UObject/Package.h"
#include "ContentBrowserModule.h"
#include "IContentBrowserSingleton.h"
#include "Framework/Application/SlateApplication.h"
#include "Framework/Docking/TabManager.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Input/SMultiLineEditableTextBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/SWindow.h"
#include "IAutomationDriverModule.h"
#include "IAutomationDriver.h"
#include "IDriverSequence.h"
#include "DriverConfiguration.h"
#include "LocateBy.h"
#include "Async/IAsyncTask.h"
#include "Serialization/JsonSerializer.h"
#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include "Windows/HideWindowsPlatformTypes.h"
#endif

namespace
{
void SetJsonNumberOrNull(const TSharedPtr<FJsonObject>& Object,const TCHAR* Name,bool bAvailable,double Value)
{
    if(bAvailable)Object->SetNumberField(Name,Value);else Object->SetField(Name,MakeShared<FJsonValueNull>());
}
void SetJsonBoolOrNull(const TSharedPtr<FJsonObject>& Object,const TCHAR* Name,bool bAvailable,bool Value)
{
    if(bAvailable)Object->SetBoolField(Name,Value);else Object->SetField(Name,MakeShared<FJsonValueNull>());
}
void SetJsonStringOrNull(const TSharedPtr<FJsonObject>& Object,const TCHAR* Name,bool bAvailable,const FString& Value)
{
    if(bAvailable)Object->SetStringField(Name,Value);else Object->SetField(Name,MakeShared<FJsonValueNull>());
}
TSharedPtr<FJsonObject> JsonPoint(double X,double Y)
{
    auto Point=MakeShared<FJsonObject>();Point->SetNumberField(TEXT("x"),X);Point->SetNumberField(TEXT("y"),Y);return Point;
}
TSharedPtr<FJsonObject> JsonRect(double Left,double Top,double Right,double Bottom)
{
    auto Rect=MakeShared<FJsonObject>();Rect->SetNumberField(TEXT("left"),Left);Rect->SetNumberField(TEXT("top"),Top);
    Rect->SetNumberField(TEXT("right"),Right);Rect->SetNumberField(TEXT("bottom"),Bottom);
    Rect->SetNumberField(TEXT("width"),Right-Left);Rect->SetNumberField(TEXT("height"),Bottom-Top);return Rect;
}
bool IsFullyInside(const FSlateRect& Rect,const FSlateRect& WorkArea)
{
    return Rect.Left>=WorkArea.Left && Rect.Top>=WorkArea.Top && Rect.Right<=WorkArea.Right && Rect.Bottom<=WorkArea.Bottom;
}
#if PLATFORM_WINDOWS
FString WindowHandleText(HWND Handle)
{
    return Handle?FString::Printf(TEXT("0x%llX"),static_cast<unsigned long long>(reinterpret_cast<UINT_PTR>(Handle))):FString();
}
bool WindowProcessId(HWND Handle,uint32& ProcessId)
{
    DWORD NativeProcessId=0;
    if(!Handle || !::IsWindow(Handle) || ::GetWindowThreadProcessId(Handle,&NativeProcessId)==0 || NativeProcessId==0)return false;
    ProcessId=static_cast<uint32>(NativeProcessId);return true;
}
bool WindowClassName(HWND Handle,FString& ClassName)
{
    WCHAR Buffer[256]={};
    if(!Handle || !::IsWindow(Handle))return false;
    const int32 Length=::GetClassNameW(Handle,Buffer,UE_ARRAY_COUNT(Buffer));
    if(Length<=0)return false;
    ClassName=FString(Length,Buffer);return true;
}
bool WindowTitleLength(HWND Handle,int32& Length)
{
    if(!Handle || !::IsWindow(Handle))return false;
    const int32 NativeLength=::GetWindowTextLengthW(Handle);
    if(NativeLength<0)return false;
    Length=NativeLength;return true;
}
TSharedPtr<FJsonObject> DescribeNativeWindow(HWND Handle)
{
    auto Object=MakeShared<FJsonObject>();
    const bool bValid=Handle && ::IsWindow(Handle);
    Object->SetBoolField(TEXT("valid"),bValid);
    SetJsonStringOrNull(Object,TEXT("hwnd"),bValid,WindowHandleText(Handle));
    uint32 ProcessId=0;const bool bHasProcessId=WindowProcessId(Handle,ProcessId);
    SetJsonNumberOrNull(Object,TEXT("processId"),bHasProcessId,ProcessId);
    FString ClassName;const bool bHasClassName=WindowClassName(Handle,ClassName);
    SetJsonStringOrNull(Object,TEXT("className"),bHasClassName,ClassName);
    int32 TitleLength=0;const bool bHasTitleLength=WindowTitleLength(Handle,TitleLength);
    SetJsonNumberOrNull(Object,TEXT("titleLength"),bHasTitleLength,TitleLength);
    return Object;
}
TSharedPtr<FJsonObject> DescribeMonitorWorkArea(HWND Handle)
{
    auto Object=MakeShared<FJsonObject>();
    HMONITOR Monitor=Handle && ::IsWindow(Handle)?::MonitorFromWindow(Handle,MONITOR_DEFAULTTONEAREST):nullptr;
    MONITORINFO Info={};Info.cbSize=sizeof(Info);
    if(!Monitor || !::GetMonitorInfoW(Monitor,&Info))
    {
        Object->SetField(TEXT("workArea"),MakeShared<FJsonValueNull>());
        Object->SetField(TEXT("nativeWindowRect"),MakeShared<FJsonValueNull>());
        Object->SetField(TEXT("fullyInside"),MakeShared<FJsonValueNull>());
        return Object;
    }
    Object->SetObjectField(TEXT("workArea"),JsonRect(Info.rcWork.left,Info.rcWork.top,Info.rcWork.right,Info.rcWork.bottom));
    RECT WindowRect={};
    if(!::GetWindowRect(Handle,&WindowRect))
    {
        Object->SetField(TEXT("nativeWindowRect"),MakeShared<FJsonValueNull>());
        Object->SetField(TEXT("fullyInside"),MakeShared<FJsonValueNull>());
        return Object;
    }
    Object->SetObjectField(TEXT("nativeWindowRect"),JsonRect(WindowRect.left,WindowRect.top,WindowRect.right,WindowRect.bottom));
    const bool bFullyInside=WindowRect.left>=Info.rcWork.left && WindowRect.top>=Info.rcWork.top
        && WindowRect.right<=Info.rcWork.right && WindowRect.bottom<=Info.rcWork.bottom;
    Object->SetBoolField(TEXT("fullyInside"),bFullyInside);
    return Object;
}
#endif
bool ReadUiJson(const FString& Path,TSharedPtr<FJsonObject>& Json,bool bNativeCheck=false)
{
    FString Normal,Root,NativeRoot,Text,Hash,Error;
    const FString StateRoot=NodeForgeInstallation::StateDirectory();
    if(!NodeForgeTestPaths::TestRoot(TEXT("AssetReadUi"),Root,Error)
        || !NodeForgeTestPaths::Detail::Canonicalize(Path,Normal,Error))return false;
    const bool Allowed=bNativeCheck
        ? NodeForgeTestPaths::TestRoot(TEXT("AssetReadNative"),NativeRoot,Error)
            && FPaths::GetCleanFilename(Normal).Equals(TEXT("NativeChecks.json"),ESearchCase::CaseSensitive)
            && NodeForgeTestPaths::IsUnder(Normal,NativeRoot/TEXT("Runs"))
        : NodeForgeTestPaths::IsUnder(Normal,Root/TEXT("Fixtures"))
            || NodeForgeTestPaths::IsUnder(Normal,Root/TEXT("Runs"))
            || (!StateRoot.IsEmpty() && NodeForgeTestPaths::IsUnder(Normal,StateRoot/TEXT("Reports/UiRules")));
    return Allowed
        && NodeForgeResourceSource::ReadText(Normal,NodeForgeEditorControl::MaxReportBytes,Text,Hash,Error)
        && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Json) && Json.IsValid();
}
class FAssetReadUiCommand : public IAutomationLatentCommand
{
public:
    FAssetReadUiCommand(FAutomationTestBase& In,const FString& Flag,const FString& Report)
        : Test(In),Ready(Flag),Output(Report),Started(FPlatformTime::Seconds()),At(Started) {}
    ~FAssetReadUiCommand() override {ReleaseDriver();}
    bool Update() override
    {
        if(FPlatformTime::Seconds()-Started>(Phase==0?600:120))
        {Row(TEXT("FiniteUiDeadline"),false);return Finish();}
        switch(Phase)
        {
        case 0:
        {
            if(!IFileManager::Get().FileExists(*Ready))return false;
            TSharedPtr<FJsonObject> Flag,Materials;FString Root,Error;
            if(!Row(TEXT("NativeGatePassedBeforeUi"),ReadUiJson(Ready,Flag)
                && ReadUiJson(Flag->GetStringField(TEXT("nativeReport")),Materials,true)
                && Materials->GetStringField(TEXT("status"))==TEXT("passed")))return Finish();
            if(!NodeForgeTestPaths::TestRoot(TEXT("AssetReadUi"),Root,Error)
                || !Row(TEXT("FrozenSourcePlanReadable"),ReadUiJson(Root/TEXT("Fixtures/Materials.json"),Materials)))return Finish();
            Source=Materials->GetArrayField(TEXT("sources"))[0]->AsObject()->GetStringField(TEXT("source"));
            UMaterial* Material=FindObject<UMaterial>(nullptr,*Source);
            if(!Row(TEXT("PreviouslyCapturedCleanSourceOnly"),Material && !Material->GetOutermost()->IsDirty()))return Finish();
            TArray<UObject*> Assets;Assets.Add(Material);
            FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().SyncBrowserToAssets(Assets,false,false);
            Service=NodeForgePanel::GetProductService();Tab=FGlobalTabmanager::Get()->TryInvokeTab(FName(TEXT("NodeForge")));
            if(!Row(TEXT("ActualProductionTabAndService"),Service && Tab))return Finish();
            Tab->DrawAttention();Input=StaticCastSharedPtr<SMultiLineEditableTextBox>(NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),TEXT("NodeForge.Input")));
            // Current production groups are an STextBlock and an SWrapBox, always visible with no collapsible state.
            Rule=NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),TEXT("NodeForge.RuleSection"));
            Copy=NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),TEXT("NodeForge.CopySection"));
            Scroll=StaticCastSharedPtr<SScrollBox>(NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),TEXT("NodeForge.PanelScroll")));
            if(!Row(TEXT("RealProductionControlsFound"),Input && Rule && Copy && Scroll))return Finish();
            BeforeText=Service->State().Input.Draft().Text;BeforeRevision=Service->State().Input.Revision();
            BeforeBaseline=Service->State().LastExportReportPath;BeforeSuccess=Service->State().LastSuccessReportPath;
            BeforeImport=Service->State().LastImportInputPath;BeforeOrigin=Service->State().Input.Provenance(FString(),FString());
            if(EnsureWindowInsideWorkArea(TEXT("phase0BeforeInspectPosition"),TEXT("NodeForge.InspectSelection"))){Next(7);return false;}
            Position(TEXT("NodeForge.InspectSelection"));Next(1);return false;
        }
        case 1:
            if(!Settled())return false;
            if(!EnableDriver() || !Click(TEXT("NodeForge.InspectSelection")))return Finish();Next(2);return false;
        case 2:
            if(!Pending.GetFuture().IsReady())return false;
            {
                const bool bClicked=Pending.GetFuture().Get();
                if(!bClicked)AddClickDiagnostic(TEXT("clickReturnedFalse"),TEXT("NodeForge.InspectSelection"),true,false);
                if(!Row(TEXT("ActualInspectButtonClicked"),bClicked))return Finish();
            }
            Next(3);return false;
        case 3:
        {
            if(!Settled())return false;
            TSharedPtr<FJsonObject> Report;InspectReport=Service->State().LastReportPath;
            if(!Row(TEXT("InspectButtonReadsRealSource"),ReadUiJson(InspectReport,Report)
                && Report->GetStringField(TEXT("mode"))==TEXT("MaterialParameters") && Report->GetStringField(TEXT("operationStatus"))==TEXT("passed")
                && Report->GetObjectField(TEXT("resourceRead"))->GetStringField(TEXT("source"))==Source))return Finish();
            if(!Row(TEXT("InspectPreservesDraftOriginRevisionBaselineAndSuccess"),Service->State().Input.Draft().Text==BeforeText
                && Service->State().Input.Revision()==BeforeRevision && Service->State().LastExportReportPath==BeforeBaseline
                && Service->State().LastSuccessReportPath==BeforeSuccess && Service->State().LastImportInputPath==BeforeImport
                && NodeForgeEditorControl::SemanticDigest(Service->State().Input.Provenance(FString(),FString()))==NodeForgeEditorControl::SemanticDigest(BeforeOrigin.ToSharedRef())))return Finish();
            Position(TEXT("NodeForge.ExportGraph"));Next(4);return false;
        }
        case 4:
            if(!Settled())return false;
            if(EnsureWindowInsideWorkArea(TEXT("phase4BeforeExportClick"),TEXT("NodeForge.ExportGraph"))){Next(8);return false;}
            if(!Click(TEXT("NodeForge.ExportGraph")))return Finish();Next(5);return false;
        case 5:
            if(!Pending.GetFuture().IsReady())return false;
            {
                const bool bClicked=Pending.GetFuture().Get();
                if(!bClicked)AddClickDiagnostic(TEXT("clickReturnedFalse"),TEXT("NodeForge.ExportGraph"),true,false);
                if(!Row(TEXT("ActualExportButtonClicked"),bClicked))return Finish();
            }
            Next(6);return false;
        case 6:
        {
            if(!Settled())return false;
            TSharedPtr<FJsonObject> Report;ExportReport=Service->State().LastExportReportPath;
            if(!Row(TEXT("ExportButtonOriginalPayloadAndVerifiedOrigin"),ReadUiJson(ExportReport,Report)
                && Report->GetStringField(TEXT("operationStatus"))==TEXT("passed")
                && Service->State().Input.Draft().Text==Report->GetStringField(TEXT("exportedRequestText"))
                && Service->State().Input.Draft().ExportOrigin && Service->State().Input.Revision()==BeforeRevision+1
                && Input->GetText().ToString()==Service->State().Input.Draft().Text
                && Service->State().Input.Draft().ExportOrigin->GetStringField(TEXT("reportSha256"))==NodeForgePrototype::FileSha256(ExportReport)))return Finish();
            const auto Payload=Report->GetObjectField(TEXT("exportedRequest"));FString Error;
            Row(TEXT("ExportUsesShortNewIdentityWithoutReservationOrGeneration"),Payload->GetStringField(TEXT("requestId")).Len()<=32
                && FPaths::GetCleanFilename(Payload->GetObjectField(TEXT("target"))->GetStringField(TEXT("assetPath"))).Len()<=32
                && NodeForgePrototype::ValidateNewTargetIdentity(Source,Payload->GetStringField(TEXT("requestId")),Payload->GetObjectField(TEXT("target"))->GetStringField(TEXT("assetPath")),Error)
                && Service->State().LastSuccessReportPath==BeforeSuccess && Service->State().LastImportInputPath==BeforeImport);
            return Finish();
        }
        case 7:
            if(!ConfirmWindowPlacementAfterWait())return false;
            Position(TEXT("NodeForge.InspectSelection"));Next(1);return false;
        case 8:
            if(!ConfirmWindowPlacementAfterWait())return false;
            if(!Click(TEXT("NodeForge.ExportGraph")))return Finish();Next(5);return false;
        default:Row(TEXT("UnexpectedUiPhase"),false);return Finish();
        }
    }
private:
    bool Row(const TCHAR* Name,bool Passed){Test.TestTrue(Name,Passed);All &= Passed;auto R=MakeShared<FJsonObject>();R->SetStringField(TEXT("case"),Name);R->SetBoolField(TEXT("passed"),Passed);Rows.Add(MakeShared<FJsonValueObject>(R));return Passed;}
    void Next(int32 Value){Phase=Value;At=FPlatformTime::Seconds();if(Value==1)Started=At;}
    bool Settled()const{return FPlatformTime::Seconds()-At>=.5;}
    bool EnsureWindowInsideWorkArea(const TCHAR* Stage,const TCHAR* Tag)
    {
        auto& App=FSlateApplication::Get();const auto Window=Tab.IsValid()?App.FindWidgetWindow(Tab.ToSharedRef()):nullptr;
        auto Diagnostic=MakeShared<FJsonObject>();Diagnostic->SetStringField(TEXT("stage"),Stage);Diagnostic->SetStringField(TEXT("tag"),Tag);
        Diagnostic->SetBoolField(TEXT("moveRequested"),false);Diagnostic->SetBoolField(TEXT("moved"),false);
        SetJsonStringOrNull(Diagnostic,TEXT("moveSkippedReason"),false,FString());WindowPlacementDiagnostics.Add(MakeShared<FJsonValueObject>(Diagnostic));
        if(!Window)
        {
            Diagnostic->SetField(TEXT("windowBefore"),MakeShared<FJsonValueNull>());Diagnostic->SetField(TEXT("workArea"),MakeShared<FJsonValueNull>());
            SetJsonBoolOrNull(Diagnostic,TEXT("windowSizeFitsWorkArea"),false,false);SetJsonBoolOrNull(Diagnostic,TEXT("fullyInsideBefore"),false,false);
            SetJsonStringOrNull(Diagnostic,TEXT("moveSkippedReason"),true,TEXT("windowUnavailable"));return false;
        }
        const FSlateRect Before=Window->GetRectInScreen();const FSlateRect WorkArea=App.GetWorkArea(Before);
        const bool bValidWorkArea=WorkArea.Right>WorkArea.Left && WorkArea.Bottom>WorkArea.Top;
        const float Width=Before.Right-Before.Left,Height=Before.Bottom-Before.Top;
        const bool bSizeFits=bValidWorkArea && Width<=WorkArea.Right-WorkArea.Left && Height<=WorkArea.Bottom-WorkArea.Top;
        const bool bFullyInside=bValidWorkArea && IsFullyInside(Before,WorkArea);
        Diagnostic->SetObjectField(TEXT("windowBefore"),JsonRect(Before.Left,Before.Top,Before.Right,Before.Bottom));
        if(bValidWorkArea)Diagnostic->SetObjectField(TEXT("workArea"),JsonRect(WorkArea.Left,WorkArea.Top,WorkArea.Right,WorkArea.Bottom));
        else Diagnostic->SetField(TEXT("workArea"),MakeShared<FJsonValueNull>());
        Diagnostic->SetBoolField(TEXT("windowSizeFitsWorkArea"),bSizeFits);Diagnostic->SetBoolField(TEXT("fullyInsideBefore"),bFullyInside);
        if(!bValidWorkArea){SetJsonStringOrNull(Diagnostic,TEXT("moveSkippedReason"),true,TEXT("workAreaUnavailable"));return false;}
        if(bFullyInside){SetJsonStringOrNull(Diagnostic,TEXT("moveSkippedReason"),true,TEXT("alreadyInside"));return false;}
        if(!bSizeFits){SetJsonStringOrNull(Diagnostic,TEXT("moveSkippedReason"),true,TEXT("windowLargerThanWorkArea"));return false;}
        const float TargetX=FMath::Clamp(Before.Left,WorkArea.Left,WorkArea.Right-Width);
        const float TargetY=FMath::Clamp(Before.Top,WorkArea.Top,WorkArea.Bottom-Height);
        Diagnostic->SetObjectField(TEXT("targetWindowPosition"),JsonPoint(TargetX,TargetY));
        Diagnostic->SetNumberField(TEXT("minimumFramesToWait"),2);Diagnostic->SetNumberField(TEXT("minimumSettledSeconds"),.5);
        Diagnostic->SetStringField(TEXT("confirmation"),TEXT("waitingForFramesAndSettled"));Window->MoveWindowTo(FVector2D(TargetX,TargetY));
        Diagnostic->SetBoolField(TEXT("moveRequested"),true);Diagnostic->SetBoolField(TEXT("moved"),true);
        PendingPlacementDiagnostic=Diagnostic;PlacementTarget=FVector2D(TargetX,TargetY);PlacementWaitFrames=0;return true;
    }
    bool ConfirmWindowPlacementAfterWait()
    {
        if(!PendingPlacementDiagnostic.IsValid())return true;
        ++PlacementWaitFrames;PendingPlacementDiagnostic->SetNumberField(TEXT("framesWaited"),PlacementWaitFrames);
        if(PlacementWaitFrames<2 || !Settled())return false;
        auto& App=FSlateApplication::Get();const auto Window=Tab.IsValid()?App.FindWidgetWindow(Tab.ToSharedRef()):nullptr;
        PendingPlacementDiagnostic->SetBoolField(TEXT("settledWaitElapsed"),true);
        if(!Window)
        {
            PendingPlacementDiagnostic->SetField(TEXT("windowAfter"),MakeShared<FJsonValueNull>());
            PendingPlacementDiagnostic->SetField(TEXT("workAreaAfter"),MakeShared<FJsonValueNull>());
            SetJsonBoolOrNull(PendingPlacementDiagnostic,TEXT("fullyInsideAfter"),false,false);
            SetJsonBoolOrNull(PendingPlacementDiagnostic,TEXT("positionApplied"),false,false);
            PendingPlacementDiagnostic->SetStringField(TEXT("confirmation"),TEXT("windowUnavailableAfterWait"));
        }
        else
        {
            const FSlateRect After=Window->GetRectInScreen();const FSlateRect WorkArea=App.GetWorkArea(After);
            const bool bValidWorkArea=WorkArea.Right>WorkArea.Left && WorkArea.Bottom>WorkArea.Top;
            const bool bFullyInside=bValidWorkArea && IsFullyInside(After,WorkArea);
            const bool bPositionApplied=FMath::Abs(After.Left-PlacementTarget.X)<=1.0f && FMath::Abs(After.Top-PlacementTarget.Y)<=1.0f;
            PendingPlacementDiagnostic->SetObjectField(TEXT("windowAfter"),JsonRect(After.Left,After.Top,After.Right,After.Bottom));
            if(bValidWorkArea)PendingPlacementDiagnostic->SetObjectField(TEXT("workAreaAfter"),JsonRect(WorkArea.Left,WorkArea.Top,WorkArea.Right,WorkArea.Bottom));
            else PendingPlacementDiagnostic->SetField(TEXT("workAreaAfter"),MakeShared<FJsonValueNull>());
            PendingPlacementDiagnostic->SetBoolField(TEXT("fullyInsideAfter"),bFullyInside);PendingPlacementDiagnostic->SetBoolField(TEXT("positionApplied"),bPositionApplied);
            PendingPlacementDiagnostic->SetStringField(TEXT("confirmation"),bFullyInside?TEXT("positionObservedInsideWorkArea"):TEXT("positionStillOutsideWorkArea"));
        }
        PendingPlacementDiagnostic.Reset();PlacementWaitFrames=0;return true;
    }
    void Position(const TCHAR* Tag){Scroll->ScrollDescendantIntoView(NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),FName(Tag)),false);}
    bool EnableDriver()
    {
        auto& Module=IAutomationDriverModule::Get();if(!Row(TEXT("DriverNotOwnedElsewhere"),!Module.IsEnabled()))return false;
        Module.Enable();DriverOwned=true;auto Config=MakeShared<FDriverConfiguration,ESPMode::ThreadSafe>();Config->ImplicitWait=FTimespan::FromSeconds(3);
        Driver=Module.CreateAsyncDriver(Config);return true;
    }
    bool Click(const TCHAR* Tag)
    {
        const auto Window=FSlateApplication::Get().FindWidgetWindow(Tab.ToSharedRef());
        const auto Button=NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),FName(Tag));
        if(!Row(TEXT("RealVisibleEnabledButton"),Window && Window->IsVisible() && Button && Button->IsEnabled() && !Service->IsBusy()))return false;
        Window->BringToFront(true);AddClickDiagnostic(TEXT("beforeClick"),Tag);Sequence=Driver->CreateSequence();Sequence->Actions().Click(By::Path(Tag));Pending=Sequence->Perform();return true;
    }
    void AddClickDiagnostic(const TCHAR* Stage,const TCHAR* Tag,bool bHasClickResult=false,bool bClickSucceeded=false)
    {
        auto& App=FSlateApplication::Get();
        const auto Cursor=App.GetCursorPos();
        auto Diagnostic=MakeShared<FJsonObject>();
        Diagnostic->SetStringField(TEXT("stage"),Stage);Diagnostic->SetStringField(TEXT("tag"),Tag);
        SetJsonBoolOrNull(Diagnostic,TEXT("clickSucceeded"),bHasClickResult,bClickSucceeded);
        Diagnostic->SetObjectField(TEXT("cursor"),JsonPoint(Cursor.X,Cursor.Y));
        Diagnostic->SetStringField(TEXT("coordinateBasis"),TEXT("Slate screen pixels and Win32 desktop pixels share the cursor coordinate space; DPI is already included in Slate local-to-screen transforms."));

        const auto Window=Tab.IsValid()?App.FindWidgetWindow(Tab.ToSharedRef()):nullptr;
        const auto Button=Tab.IsValid()?NodeForgePanel::FindTaggedForChecks(Tab->GetContent(),FName(Tag)):nullptr;
        auto ButtonGeometry=MakeShared<FJsonObject>();
        if(Button)
        {
            const FGeometry& Geometry=Button->GetTickSpaceGeometry();
            const auto Position=Geometry.GetAbsolutePosition();
            const auto Size=Geometry.GetAbsoluteSize();
            const auto Center=Geometry.GetAbsolutePositionAtCoordinates(FVector2f(0.5f,0.5f));
            ButtonGeometry->SetObjectField(TEXT("position"),JsonPoint(Position.X,Position.Y));
            ButtonGeometry->SetObjectField(TEXT("size"),JsonPoint(Size.X,Size.Y));
            ButtonGeometry->SetObjectField(TEXT("center"),JsonPoint(Center.X,Center.Y));
        }
        else
        {
            ButtonGeometry->SetField(TEXT("position"),MakeShared<FJsonValueNull>());
            ButtonGeometry->SetField(TEXT("size"),MakeShared<FJsonValueNull>());
            ButtonGeometry->SetField(TEXT("center"),MakeShared<FJsonValueNull>());
        }
        Diagnostic->SetObjectField(TEXT("buttonGeometry"),ButtonGeometry);

        auto WindowJson=MakeShared<FJsonObject>();
        if(Window)
        {
            const FSlateRect Rect=Window->GetRectInScreen();
            WindowJson->SetObjectField(TEXT("screenRect"),JsonRect(Rect.Left,Rect.Top,Rect.Right,Rect.Bottom));
            WindowJson->SetBoolField(TEXT("isRegularWindow"),Window->IsRegularWindow());
            const auto ActiveWindow=App.GetActiveTopLevelWindow();
            WindowJson->SetBoolField(TEXT("isActiveTopLevelWindow"),ActiveWindow.IsValid() && ActiveWindow==Window);
            WindowJson->SetNumberField(TEXT("dpiScale"),Window->GetDPIScaleFactor());
        }
        else
        {
            WindowJson->SetField(TEXT("screenRect"),MakeShared<FJsonValueNull>());
            WindowJson->SetField(TEXT("isRegularWindow"),MakeShared<FJsonValueNull>());
            WindowJson->SetField(TEXT("isActiveTopLevelWindow"),MakeShared<FJsonValueNull>());
            WindowJson->SetField(TEXT("dpiScale"),MakeShared<FJsonValueNull>());
        }
        Diagnostic->SetObjectField(TEXT("window"),WindowJson);

        auto SlateHit=MakeShared<FJsonObject>();
        TArray<TSharedRef<SWindow>> VisibleWindows;App.GetAllVisibleWindowsOrdered(VisibleWindows);
        const FWidgetPath HitPath=App.LocateWindowUnderMouse(Cursor,VisibleWindows);
        SlateHit->SetBoolField(TEXT("found"),HitPath.IsValid());
        if(HitPath.IsValid())
        {
            SlateHit->SetBoolField(TEXT("windowMatchesLabelWindow"),Window && HitPath.GetWindow()==Window.ToSharedRef());
            const auto Leaf=HitPath.GetLastWidget();
            SlateHit->SetStringField(TEXT("leafWidgetType"),Leaf->GetTypeAsString());
            const FName LeafTag=Leaf->GetTag();
            SetJsonStringOrNull(SlateHit,TEXT("leafWidgetTag"),!LeafTag.IsNone(),LeafTag.ToString());
        }
        else
        {
            SlateHit->SetField(TEXT("windowMatchesLabelWindow"),MakeShared<FJsonValueNull>());
            SlateHit->SetField(TEXT("leafWidgetType"),MakeShared<FJsonValueNull>());
            SlateHit->SetField(TEXT("leafWidgetTag"),MakeShared<FJsonValueNull>());
        }
        Diagnostic->SetObjectField(TEXT("slateHit"),SlateHit);

        auto Win32=MakeShared<FJsonObject>();
        Win32->SetNumberField(TEXT("currentProcessId"),FPlatformProcess::GetCurrentProcessId());
#if PLATFORM_WINDOWS
        const HWND Foreground=::GetForegroundWindow();
        POINT PhysicalCursor={};PhysicalCursor.x=FMath::RoundToInt(Cursor.X);PhysicalCursor.y=FMath::RoundToInt(Cursor.Y);
        const HWND Hit=::WindowFromPoint(PhysicalCursor);
        const HWND HitRoot=Hit?::GetAncestor(Hit,GA_ROOT):nullptr;
        const auto NativeWindow=Window?Window->GetNativeWindow():nullptr;
        const HWND Label=NativeWindow.IsValid()?reinterpret_cast<HWND>(NativeWindow->GetOSWindowHandle()):nullptr;
        Win32->SetObjectField(TEXT("foregroundWindow"),DescribeNativeWindow(Foreground));
        Win32->SetObjectField(TEXT("windowFromPoint"),DescribeNativeWindow(Hit));
        Win32->SetObjectField(TEXT("windowFromPointRoot"),DescribeNativeWindow(HitRoot));
        Win32->SetObjectField(TEXT("labelWindow"),DescribeNativeWindow(Label));
        SetJsonBoolOrNull(Win32,TEXT("foregroundMatchesLabelWindow"),Foreground && Label,Foreground==Label);
        SetJsonBoolOrNull(Win32,TEXT("windowFromPointMatchesLabelWindow"),Hit && Label,Hit==Label);
        SetJsonBoolOrNull(Win32,TEXT("windowFromPointRootMatchesLabelWindow"),HitRoot && Label,HitRoot==Label);
        SetJsonBoolOrNull(Win32,TEXT("foregroundMatchesWindowFromPointRoot"),Foreground && HitRoot,Foreground==HitRoot);
        Win32->SetObjectField(TEXT("monitor"),DescribeMonitorWorkArea(Label));
#else
        Win32->SetField(TEXT("foregroundWindow"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("windowFromPoint"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("windowFromPointRoot"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("labelWindow"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("foregroundMatchesLabelWindow"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("windowFromPointMatchesLabelWindow"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("windowFromPointRootMatchesLabelWindow"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("foregroundMatchesWindowFromPointRoot"),MakeShared<FJsonValueNull>());
        Win32->SetField(TEXT("monitor"),MakeShared<FJsonValueNull>());
#endif
        Diagnostic->SetObjectField(TEXT("win32"),Win32);
        ClickDiagnostics.Add(MakeShared<FJsonValueObject>(Diagnostic));
    }
    void ReleaseDriver()
    {
        if(!DriverOwned)return;
        if(Pending.GetFuture().IsValid() && !Pending.GetFuture().IsReady())if(const auto Task=Pending.GetTask())Task->Cancel();
        Sequence.Reset();Driver.Reset();IAutomationDriverModule::Get().Disable();DriverOwned=false;
    }
    bool Finish()
    {
        ReleaseDriver();Row(TEXT("DriverReleased"),!IAutomationDriverModule::Get().IsEnabled());auto Report=MakeShared<FJsonObject>();
        Report->SetStringField(TEXT("status"),All?TEXT("passed"):TEXT("failed"));Report->SetNumberField(TEXT("pid"),FPlatformProcess::GetCurrentProcessId());
        Report->SetStringField(TEXT("moduleSha256"),NodeForgePrototype::FileSha256(FModuleManager::Get().GetModuleFilename(TEXT("NodeForgeEditor"))));
        Report->SetStringField(TEXT("inspectReport"),InspectReport);Report->SetStringField(TEXT("exportReport"),ExportReport);Report->SetArrayField(TEXT("cases"),Rows);
        Report->SetArrayField(TEXT("clickDiagnostics"),ClickDiagnostics);
        Report->SetArrayField(TEXT("windowPlacementDiagnostics"),WindowPlacementDiagnostics);
        Report->SetStringField(TEXT("scope"),TEXT("Two actual production buttons via AutomationDriver; selection/button targets positioned by native UI APIs. No generation, source save or channel shutdown. MCP next explicitly loads original prepared export."));
        Test.TestTrue(TEXT("FreshUiReportSaved"),NodeForgePrototype::WriteJson(Report,Output));return true;
    }
    FAutomationTestBase& Test;FString Ready,Output,Source,BeforeText,BeforeBaseline,BeforeSuccess,BeforeImport,InspectReport,ExportReport;
    TSharedPtr<FNodeForgeEditorControlService> Service;TSharedPtr<SDockTab> Tab;TSharedPtr<SMultiLineEditableTextBox> Input;
    TSharedPtr<SWidget> Rule,Copy;TSharedPtr<SScrollBox> Scroll;TSharedPtr<FJsonObject> BeforeOrigin;
    TSharedPtr<IAsyncAutomationDriver,ESPMode::ThreadSafe> Driver;TSharedPtr<IAsyncDriverSequence,ESPMode::ThreadSafe> Sequence;TAsyncResult<bool> Pending;
    TArray<TSharedPtr<FJsonValue>> Rows,ClickDiagnostics,WindowPlacementDiagnostics;TSharedPtr<FJsonObject> PendingPlacementDiagnostic;FVector2D PlacementTarget;
    double Started,At;uint64 BeforeRevision=0;int32 Phase=0,PlacementWaitFrames=0;bool All=true,DriverOwned=false;
};
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FNodeForgeAssetReadUiTest,"NodeForge.AssetReadUi",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FNodeForgeAssetReadUiTest::RunTest(const FString& Parameters)
{
    FString Ready,Output,Root,CanonicalReady,CanonicalOutput,Error;
    const TArray<FString> ExpectedProject={TEXT("ValidationProject"),TEXT("InstalledOnly"),TEXT("NFCUiApiLab"),TEXT("NFCUiApiLab.uproject")};
    if(IsRunningCommandlet() || !FSlateApplication::IsInitialized() || FPaths::GetBaseFilename(FPaths::GetProjectFilePath())!=TEXT("NFCUiApiLab")
        || !FParse::Value(FCommandLine::Get(),TEXT("NFAssetReadUiReady="),Ready) || !FParse::Value(FCommandLine::Get(),TEXT("NFAssetReadUiReport="),Output)
        || !NodeForgeTestPaths::TestRoot(TEXT("AssetReadUi"),Root,Error)
        || !NodeForgeTestPaths::Detail::Canonicalize(Ready,CanonicalReady,Error)
        || !NodeForgeTestPaths::Detail::Canonicalize(Output,CanonicalOutput,Error)
        || !NodeForgeTestPaths::IsUnder(CanonicalReady,Root/TEXT("Runs"))
        || !NodeForgeTestPaths::IsUnder(CanonicalOutput,Root/TEXT("Runs")) || IFileManager::Get().FileExists(*CanonicalOutput)
        || !NodeForgeTestPaths::RequireProjectPathEndsWith(ExpectedProject,Error))
    {AddError(TEXT("Prepared finite B3 UI inputs, fresh report and real reused Editor required"));return false;}
    AddCommand(new FAssetReadUiCommand(*this,Ready,Output));return true;
}
#endif
