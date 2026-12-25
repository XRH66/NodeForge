#include "NodeForgePanel.h"
#include "Modules/ModuleManager.h"
#include "NodeForgePrototype.h"
#include "NodeForgeInstallationPanel.h"
#include "NodeForgeInstallation.h"
#include "NodeForgeResultView.h"
#include "NodeForgePanelState.h"
#include "NodeForgeEditorControlService.h"
#include "NodeForgeEditorControlChannel.h"
#include "ILiveCodingModule.h"
#include "Containers/Ticker.h"
#include "Misc/CommandLine.h"
#include "ContentBrowserModule.h"
#include "IContentBrowserSingleton.h"
#include "IContentBrowserDataModule.h"
#include "ContentBrowserDataSubsystem.h"
#include "AssetRegistry/AssetData.h"
#include "Editor.h"
#include "Subsystems/AssetEditorSubsystem.h"
#include "DesktopPlatformModule.h"
#include "IDesktopPlatform.h"
#include "Interfaces/IPluginManager.h"
#include "ToolMenus.h"
#include "Framework/Application/SlateApplication.h"
#include "Framework/Docking/TabManager.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformApplicationMisc.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/ScopedSlowTask.h"
#include "Misc/EngineVersion.h"
#include "Serialization/Archive.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Styling/AppStyle.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SMultiLineEditableTextBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SExpandableArea.h"
#include "Widgets/Layout/SWrapBox.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Input/SComboButton.h"
#include "Widgets/Layout/SScrollBar.h"
#include "Widgets/SWindow.h"
#include "Brushes/SlateImageBrush.h"
#include "Brushes/SlateDynamicImageBrush.h"
#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateNoResource.h"
#include "InputCoreTypes.h"
#include "NodeForgeProductInfo.h"
#include "NodeForgePanelPreferences.h"
#include "NodeForgeGraphCodec.h"
#include "Misc/Base64.h"
#include "Windows/WindowsHWrapper.h"

// The image widget owns its brush, including in independently closing windows.
class SNodeForgeClientIcon : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SNodeForgeClientIcon) : _Size(22,22) {}
        SLATE_ARGUMENT(FString, Path)
        SLATE_ARGUMENT(FString, Letter)
        SLATE_ARGUMENT(FVector2D, Size)
    SLATE_END_ARGS()
    void Construct(const FArguments& Args)
    {
        if(!Args._Path.IsEmpty()&&IFileManager::Get().FileExists(*Args._Path))
        {
            if(FPaths::GetExtension(Args._Path)==TEXT("svg"))Brush=MakeShared<FSlateVectorImageBrush>(Args._Path,Args._Size);
            else Brush=MakeShared<FSlateDynamicImageBrush>(FName(*Args._Path),Args._Size);
            ChildSlot[SNew(SBox).WidthOverride(Args._Size.X).HeightOverride(Args._Size.Y)[SNew(SImage).Image(Brush.Get())]];
        }
        else ChildSlot[SNew(SBox).WidthOverride(Args._Size.X).HeightOverride(Args._Size.Y).HAlign(HAlign_Center).VAlign(VAlign_Center)
            [SNew(STextBlock).Text(FText::FromString(Args._Letter.Left(1)))]];
    }
private:
    TSharedPtr<FSlateBrush> Brush;
};

// Animate only positional reflow. Layout, text size and hit targets stay native.
class SNodeForgeMotion : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SNodeForgeMotion) {} SLATE_DEFAULT_SLOT(FArguments, Content) SLATE_END_ARGS()
    void Construct(const FArguments& Args)
    {
        BOOL Animate=1;
        bAnimate=SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION,0,&Animate,0)&&Animate;
        ChildSlot[Args._Content.Widget];
    }
    virtual void Tick(const FGeometry& Geometry,double Time,float Delta) override
    {
        SCompoundWidget::Tick(Geometry,Time,Delta);
        const FVector2D Next=Geometry.GetAccumulatedLayoutTransform().GetTranslation();
        const float Scale=Geometry.GetAccumulatedLayoutTransform().GetScale();
        if(bInitialized&&bAnimate&&Scale>0&&!Next.Equals(Previous,0.5f))
        { Offset=Offset+(Previous-Next)/Scale;Started=Time; }
        Previous=Next;bInitialized=true;
        const float Progress=FMath::Clamp(float((Time-Started)/0.14),0.0f,1.0f);
        const float Remaining=FMath::Pow(1.0f-Progress,3.0f);
        SetRenderTransform(FSlateRenderTransform(Offset*Remaining));
        if(Progress>=1)Offset=FVector2D::ZeroVector;
    }
private:
    FVector2D Previous=FVector2D::ZeroVector,Offset=FVector2D::ZeroVector;
    double Started=0;
    bool bAnimate=true,bInitialized=false;
};


// Shared by the header, input tools and inline results. Narrowing only reflows
// the two groups; their individual left/right alignment never changes.
class SNodeForgeAlignedRow : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SNodeForgeAlignedRow) : _LeftWidthHint(180.0f) {}
        SLATE_NAMED_SLOT(FArguments, Left)
        SLATE_NAMED_SLOT(FArguments, Right)
        SLATE_ARGUMENT(float, LeftWidthHint)
    SLATE_END_ARGS()
    void Construct(const FArguments& Args)
    {
        Left=Args._Left.Widget;Right=Args._Right.Widget;LeftWidthHint=Args._LeftWidthHint;Rebuild(false);
    }
    virtual void Tick(const FGeometry& Geometry,double Time,float Delta) override
    {
        SCompoundWidget::Tick(Geometry,Time,Delta);
        const float Width=Geometry.GetLocalSize().X;
        if(Width<=0)return;
        const bool Wrap=Width<LeftWidthHint+Right->GetDesiredSize().X+12;
        if(Wrap!=bWrapped)Rebuild(Wrap);
    }
private:
    void Rebuild(bool Wrap)
    {
        bWrapped=Wrap;
        if(Wrap)ChildSlot[SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Fill)[Left.ToSharedRef()]
            +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Right).Padding(0,6,0,0)[Right.ToSharedRef()]];
        else ChildSlot[SNew(SHorizontalBox)
            +SHorizontalBox::Slot().FillWidth(1).HAlign(HAlign_Fill).VAlign(VAlign_Center).Padding(0,0,12,0)[Left.ToSharedRef()]
            +SHorizontalBox::Slot().AutoWidth().HAlign(HAlign_Right).VAlign(VAlign_Center)[Right.ToSharedRef()]];
    }
    TSharedPtr<SWidget> Left,Right;
    float LeftWidthHint=180;
    bool bWrapped=false;
};

class SNodeForgePanel : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SNodeForgePanel) {}
        SLATE_ARGUMENT(FString, ReviewReportPath)
        SLATE_ARGUMENT(TSharedPtr<FNodeForgeEditorControlService>, SharedService)
    SLATE_END_ARGS()

    void Construct(const FArguments& Arguments)
    {
        Service = Arguments._SharedService.IsValid() ? Arguments._SharedService : MakeShared<FNodeForgeEditorControlService>();
        Service->AttachPanel();
        if(!Arguments._ReviewReportPath.IsEmpty())
        {
            State().LastReportPath=Arguments._ReviewReportPath;TSharedPtr<FJsonObject> Report;
            if(!ReadCurrentReport(Report))State().LastReportPath.Empty();
        }
        const FSlateColor Muted=FSlateColor::UseSubduedForeground();
        PreferencesLoaded=Preferences.Load(PreferencesError);
        BrowseButtonStyle=FAppStyle::Get().GetWidgetStyle<FButtonStyle>(TEXT("Button"));
        BrowseButtonStyle.SetNormalPadding(FMargin(0)).SetPressedPadding(FMargin(0));
        const auto Plugin=IPluginManager::Get().FindPlugin(TEXT("NodeForge"));
        const FString Resources=Plugin ? Plugin->GetBaseDir()/TEXT("Resources/Ui") : FString();
        Brand=MakeShared<FSlateDynamicImageBrush>(FName(*(Resources/TEXT("BrandIcon.png"))),FVector2D(23,23));
        Wordmark=MakeShared<FSlateVectorImageBrush>(Resources/TEXT("WordmarkDark.svg"),FVector2D(176,25));
        InputStyle=FAppStyle::Get().GetWidgetStyle<FEditableTextBoxStyle>(TEXT("NormalEditableTextBox"));
        InputStyle.BackgroundImageNormal=FSlateNoResource();InputStyle.BackgroundImageHovered=FSlateNoResource();
        InputStyle.BackgroundImageFocused=FSlateNoResource();InputStyle.BackgroundImageReadOnly=FSlateNoResource();
        InputStyle.TextStyle.SetFont(FAppStyle::Get().GetWidgetStyle<FTextBlockStyle>(TEXT("MonospacedText")).Font);
        SAssignNew(InputScrollbar,SScrollBar).Tag(TEXT("NodeForge.InputScrollbar")).Thickness(FVector2D(6,6)).AlwaysShowScrollbar(false)
            .AlwaysShowScrollbarTrack(false).HideWhenNotInUse(true);
        SAssignNew(PasteBox,SMultiLineEditableTextBox).Tag(TEXT("NodeForge.Input")).Style(&InputStyle)
            .Text(FText::FromString(State().Input.Draft().Text))
            .HintText(FText::FromString(TEXT("在这里粘贴 NodeForgeGraph JSON\n也可以载入 JSON 文件。")))
            .Padding(0).Margin(FMargin(12,8)).LineHeightPercentage(1.5f).VScrollBarPadding(FMargin(0)).VScrollBar(InputScrollbar).AutoWrapText(false)
            .IsEnabled_Lambda([this](){return !Service->IsBusy();}).OnTextChanged(this,&SNodeForgePanel::DraftChanged);
        const auto Paste=Action(TEXT("粘贴"),TEXT("NodeForge.Paste"),FOnClicked::CreateSP(this,&SNodeForgePanel::PasteInput),[this](){return !Service->IsBusy();});
        const auto Load=Action(TEXT("载入"),TEXT("NodeForge.LoadFile"),FOnClicked::CreateSP(this,&SNodeForgePanel::ShowLoadDialog),[this](){return !Service->IsBusy();});
        const auto MainActions=SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
            +SWrapBox::Slot()[Action(TEXT("恢复输入"),TEXT("NodeForge.RestoreInput"),FOnClicked::CreateSP(this,&SNodeForgePanel::RestoreInput),[this](){return !Service->IsBusy()&&State().Input.CanRestore();})]
            +SWrapBox::Slot()[Action(TEXT("新建副本"),TEXT("NodeForge.PrepareCopy"),FOnClicked::CreateSP(this,&SNodeForgePanel::PrepareNewCopy),[this](){return CanUseDraft();})]
            +SWrapBox::Slot()[Action(TEXT("检查"),TEXT("NodeForge.Preflight"),FOnClicked::CreateSP(this,&SNodeForgePanel::PreflightGraph),[this](){return CanUseDraft();})]
            +SWrapBox::Slot()[Action(TEXT("生成"),TEXT("NodeForge.Generate"),FOnClicked::CreateSP(this,&SNodeForgePanel::ImportPaste),[this](){return CanUseDraft();},true)];
        const auto Copies=SNew(SWrapBox).Tag(TEXT("NodeForge.CopySection")).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
            +SWrapBox::Slot()[Action(TEXT("导出构图"),TEXT("NodeForge.ExportGraph"),FOnClicked::CreateSP(this,&SNodeForgePanel::ExportSelectedGraph),[this](){return !Service->IsBusy();})]
            +SWrapBox::Slot()[Action(TEXT("查看差异"),TEXT("NodeForge.PreviewGraph"),FOnClicked::CreateSP(this,&SNodeForgePanel::PreviewGraph),[this](){return !Service->IsBusy()&&State().Input.Draft().ExportOrigin.IsValid();})]
            +SWrapBox::Slot()[Action(TEXT("复用上次构图"),TEXT("NodeForge.Relayout"),FOnClicked::CreateSP(this,&SNodeForgePanel::RelayoutSuccess),[this](){return !Service->IsBusy()&&!State().LastImportInputPath.IsEmpty();})];
        const auto Rules=SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
            +SWrapBox::Slot()[Action(TEXT("材质规则"),TEXT("NodeForge.RulesMaterial"),FOnClicked::CreateSP(this,&SNodeForgePanel::MaterialRules),[this](){return !Service->IsBusy();})]
            +SWrapBox::Slot()[Action(TEXT("蓝图规则"),TEXT("NodeForge.RulesBlueprint"),FOnClicked::CreateSP(this,&SNodeForgePanel::BlueprintRules),[this](){return !Service->IsBusy();})]
            +SWrapBox::Slot()[Action(TEXT("导出规则"),TEXT("NodeForge.Catalog"),FOnClicked::CreateSP(this,&SNodeForgePanel::RunReadOnly),[this](){return !Service->IsBusy();})]
            +SWrapBox::Slot()[Action(TEXT("读取资源"),TEXT("NodeForge.InspectSelection"),FOnClicked::CreateSP(this,&SNodeForgePanel::InspectSelectedResource),[this](){return !Service->IsBusy();})]
            +SWrapBox::Slot()[Action(TEXT("复制选中给AI"),TEXT("NodeForge.CopySelectedForAi"),FOnClicked::CreateSP(this,&SNodeForgePanel::CopySelectedResourcesForAi),[this](){return !Service->IsBusy();},false,136)]
            +SWrapBox::Slot()[Action(TEXT("复制内容"),TEXT("NodeForge.CopyReadOnly"),FOnClicked::CreateSP(this,&SNodeForgePanel::CopyReadOnly),[this](){return !Service->IsBusy()&&!State().LastReadOnlyData.IsEmpty();})];
        ChildSlot
        [SNew(SBorder).BorderImage(&Background).Padding(12)
            [SNew(SScrollBox).Tag(TEXT("NodeForge.PanelScroll"))
                +SScrollBox::Slot()
                [SNew(SVerticalBox)
                    +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,6)
                    [SNew(SNodeForgeAlignedRow).LeftWidthHint(208)
                        .Left()
                        [SNew(SHorizontalBox)
                            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,9,0)[SNew(SImage).Image(Brand.Get())]
                            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[SNew(SImage).Image(Wordmark.Get())]]
                        .Right()
                        [SNew(SHorizontalBox)
                            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,10,0)
                            [TextAction(TEXT("使用手册"),TEXT("NodeForge.Manual"),FOnClicked::CreateSP(this,&SNodeForgePanel::OpenManual),[](){return true;})]
                            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,6,0)
                            [SNew(SBox).MinDesiredWidth(112).MaxDesiredWidth(200).HeightOverride(24)
                             [SAssignNew(AiButton,SComboButton).Tag(TEXT("NodeForge.AiMenu")).HasDownArrow(true)
                                .ToolTipText_Lambda([this](){return FText::FromString(ClientOnlineToolTip());})
                                .ContentPadding(FMargin(6,2)).OnGetMenuContent(this,&SNodeForgePanel::BuildAiMenu)
                                .ButtonContent()[SNew(SHorizontalBox)
                                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,5,0)[SAssignNew(CurrentIconBox,SBox).WidthOverride(16).HeightOverride(16)]
                                    +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[SNew(STextBlock).Text_Lambda([this](){return FText::FromString(CurrentClientName());})]
                                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(5,0,0,0)
                                        [SNew(STextBlock).Text(FText::FromString(TEXT("●"))).ColorAndOpacity_Lambda([this](){const auto Channel=NodeForgePanel::GetControlChannel();
                                            return Channel&&Channel->HasAnyConnectedClient()?FSlateColor(FLinearColor::FromSRGBColor(FColor(70,174,118))):FSlateColor::UseSubduedForeground();})]]]]
                            +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
                            [SNew(SBox).WidthOverride(24).HeightOverride(24)
                                [SNew(SButton).Tag(TEXT("NodeForge.Settings")).ButtonStyle(FAppStyle::Get(),TEXT("SimpleButton"))
                                    .ToolTipText(FText::FromString(TEXT("NodeForge 设置"))).ContentPadding(3)
                                    .OnClicked(this,&SNodeForgePanel::OpenSettings)
                                    [SNew(SImage).Image(FAppStyle::GetBrush(TEXT("Icons.Settings")))]]]]]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,2,0,8)
                    [SNew(STextBlock).ColorAndOpacity(Muted).AutoWrapText(true).Text_Lambda([]()
                        {return FText::FromString(FString::Printf(TEXT("工程：%s · UE %s"),*FPaths::GetBaseFilename(FPaths::GetProjectFilePath()),
                            *FEngineVersion::Current().ToString(EVersionComponent::Patch)));})]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,4)
                    [SNew(SNodeForgeAlignedRow).LeftWidthHint(100)
                        .Left()[SNew(STextBlock).Text(FText::FromString(TEXT("构图输入")))]
                        .Right()[SNew(SWrapBox).PreferredSize(230).HAlign(HAlign_Right).InnerSlotPadding(FVector2D(6,6))
                            +SWrapBox::Slot()[Paste]+SWrapBox::Slot()[Load]]]
                    +SVerticalBox::Slot().AutoHeight()
                    [SNew(SBox).HeightOverride_Lambda([this](){return InputHeight;})
                        [SNew(SBorder).BorderImage(FAppStyle::GetBrush(TEXT("WhiteBrush"))).Padding(1)
                            .BorderBackgroundColor_Lambda([this](){return PasteBox->HasAnyUserFocus()?FLinearColor::FromSRGBColor(FColor(0,112,224)):FLinearColor::FromSRGBColor(FColor(56,56,56));})
                            [SNew(SBorder).BorderImage(FAppStyle::GetBrush(TEXT("WhiteBrush"))).BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(15,15,15))).Padding(0)
                             [PasteBox.ToSharedRef()]]]]
                    +SVerticalBox::Slot().AutoHeight()
                    [SAssignNew(ResizeHandle,SBorder).Tag(TEXT("NodeForge.ResizeInput")).BorderImage(FAppStyle::GetBrush(TEXT("NoBorder")))
                        .Padding(0).Cursor(EMouseCursor::ResizeUpDown)
                        .OnMouseButtonDown_Lambda([this](const FGeometry&,const FPointerEvent& E)
                            {if(E.GetEffectingButton()!=EKeys::LeftMouseButton)return FReply::Unhandled();ResizeStart=E.GetScreenSpacePosition().Y;ResizeInitial=InputHeight;return FReply::Handled().CaptureMouse(ResizeHandle.ToSharedRef());})
                        .OnMouseMove_Lambda([this](const FGeometry& G,const FPointerEvent& E)
                            {if(!ResizeHandle->HasMouseCapture())return FReply::Unhandled();InputHeight=FMath::Clamp(ResizeInitial+(E.GetScreenSpacePosition().Y-ResizeStart)/G.Scale,180.0f,1400.0f);return FReply::Handled();})
                        .OnMouseButtonUp_Lambda([](const FGeometry&,const FPointerEvent&){return FReply::Handled().ReleaseMouseCapture();})
                        [SNew(SBox).HeightOverride(4)]]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,2,0,4)
                    [SNew(SNodeForgeAlignedRow).LeftWidthHint(180)
                        .Left()
                        [SNew(STextBlock).Tag(TEXT("NodeForge.InputSource")).AutoWrapText(true).ColorAndOpacity(Muted)
                            .Text_Lambda([this](){return FText::FromString(InputSummary());})]
                        .Right()[SNew(SWrapBox).PreferredSize(320).HAlign(HAlign_Right).InnerSlotPadding(FVector2D(14,4))
                        +SWrapBox::Slot()[TextAction(TEXT("打开生成资产"),TEXT("NodeForge.OpenAsset"),FOnClicked::CreateSP(this,&SNodeForgePanel::OpenAsset),[this](){return CanUseResultAsset();})]
                        +SWrapBox::Slot()[TextAction(TEXT("定位生成资产"),TEXT("NodeForge.LocateAsset"),FOnClicked::CreateSP(this,&SNodeForgePanel::LocateAsset),[this](){return CanUseResultAsset();})]
                        +SWrapBox::Slot()[TextAction(TEXT("复制报错给AI"),TEXT("NodeForge.CopyErrorForAi"),FOnClicked::CreateSP(this,&SNodeForgePanel::CopyErrorForAi),[this](){return CanCopyErrorForAi();})]
                        +SWrapBox::Slot()[TextAction(TEXT("报告"),TEXT("NodeForge.Report"),FOnClicked::CreateSP(this,&SNodeForgePanel::OpenReport),[this](){return !Service->IsBusy()&&HasReport();})]]]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,6,0,8)[MainActions]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,4)[SNew(STextBlock).Text(FText::FromString(TEXT("构图与副本")))]
                    +SVerticalBox::Slot().AutoHeight()[Copies]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,4)[SNew(STextBlock).Tag(TEXT("NodeForge.RuleSection")).Text(FText::FromString(TEXT("规则与资源")))]
                    +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,4)
                    [SNew(SBox).HeightOverride(24)[SAssignNew(RuleQueryBox,SEditableTextBox)
                        .HintText(FText::FromString(TEXT("节点或函数名称；留空查询该类全部规则")))
                        .IsEnabled_Lambda([this](){return !Service->IsBusy();})]]
                    +SVerticalBox::Slot().AutoHeight()[Rules]
                ]
            ]
        ];
        RefreshClientIcon();
        SyncConnectedClients();
    }

    virtual ~SNodeForgePanel() override { if(auto Window=DialogWindow.Pin())Window->RequestDestroyWindow(); if(Service) Service->DetachPanel(); }
    virtual void Tick(const FGeometry& Geometry, const double Time, const float DeltaTime) override
    {
        SCompoundWidget::Tick(Geometry, Time, DeltaTime);
        SyncDraftToView();
        SyncConnectedClients();
    }

private:
    TSharedRef<SWidget> Action(const TCHAR* Label,const TCHAR* WidgetTag,const FOnClicked& Click,TFunction<bool()> Enabled,bool Primary=false,float Width=112)
    {
        return SNew(SNodeForgeMotion)[SNew(SBox).WidthOverride(Width).HeightOverride(24)
            [SNew(SButton).Tag(FName(WidgetTag)).ButtonStyle(FAppStyle::Get(),Primary?TEXT("PrimaryButton"):TEXT("Button"))
                .ContentPadding(FMargin(6,2)).OnClicked(Click).IsEnabled_Lambda(MoveTemp(Enabled))
                [SNew(STextBlock).Text(FText::FromString(Label)).Font(FAppStyle::GetFontStyle(TEXT("NormalFont")))]]];
    }
    TSharedRef<SWidget> TextAction(const TCHAR* Label,const TCHAR* WidgetTag,const FOnClicked& Click,TFunction<bool()> Enabled)
    {
        const bool DependsOnResult=FString(WidgetTag).Contains(TEXT("Asset"))||FString(WidgetTag)==TEXT("NodeForge.Report")||FString(WidgetTag)==TEXT("NodeForge.CopyErrorForAi");
        return SNew(SButton).Tag(FName(WidgetTag)).ButtonStyle(FAppStyle::Get(),TEXT("SimpleButton")).ContentPadding(FMargin(0,3))
            .OnClicked(Click).IsEnabled_Lambda([Enabled](){return Enabled();})
            .Visibility_Lambda([Enabled,DependsOnResult](){return DependsOnResult&&!Enabled()?EVisibility::Collapsed:EVisibility::Visible;})
            [SNew(STextBlock).Text(FText::FromString(Label)).ColorAndOpacity(FSlateColor::UseSubduedForeground())];
    }
    bool CanUseDraft() const { return !Service->IsBusy()&&!State().Input.Draft().Text.TrimStartAndEnd().IsEmpty(); }
    bool CanUseResultAsset() const { return !Service->IsBusy()&&!ResultIsStale()&&!State().LastAssetPath.IsEmpty(); }
    bool CanCopyErrorForAi() const
    {
        if (Service->IsBusy() || !HasReport()) return false;
        return State().ResultText.Contains(TEXT("未通过")) || State().ResultText.Contains(TEXT("失败")) || State().ResultText.Contains(TEXT("诊断"));
    }
    FString InputSummary() const
    {
        if(Service->IsBusy())return TEXT("正在处理…");
        const bool ShowNorm=!NormalizationSummary.IsEmpty()&&State().Input.Draft().Text==NormalizationSummaryText;
        auto WithNorm=[&](FString Text){if(ShowNorm&&!Text.Contains(NormalizationSummary))Text+=TEXT(" ")+NormalizationSummary;return Text;};
        if(ResultIsStale())return WithNorm(TEXT("输入已更新；上次结果已过期。 ")+State().Input.DescribeSource());
        if(!State().ResultText.IsEmpty())
        {
            FString Status=State().ResultText;int32 End;
            if(Status.FindChar(TEXT('\n'),End))Status.LeftInline(End);
            return WithNorm(State().ResultNotice.IsEmpty()?Status:Status+TEXT(" ")+State().ResultNotice);
        }
        if(!State().ResultNotice.IsEmpty())return WithNorm(State().ResultNotice);
        return State().Input.DescribeSource();
    }
    bool NormalizeTextForUi(const FString& InText, FString& OutText, FString& OutSummary)
    {
        OutText = InText;
        OutSummary.Empty();
        FString Catalog, Error;
        if (!NodeForgeInstallation::CatalogIdentity(Catalog, Error) || Catalog.IsEmpty())
        {
            const FString CatalogReport = Workspace() / TEXT("Reports/UiRules") / (FGuid::NewGuid().ToString(EGuidFormats::Digits) + TEXT(".json"));
            NodeForgePrototype::Execute(TEXT("GraphCatalog"), FString(), CatalogReport);
            NodeForgeInstallation::CatalogIdentity(Catalog, Error);
        }
        else if (!NodeForgeNodeDefinitions::Capabilities(Catalog).IsKnown())
        {
            const FString CatalogReport = Workspace() / TEXT("Reports/UiRules") / (FGuid::NewGuid().ToString(EGuidFormats::Digits) + TEXT(".json"));
            NodeForgePrototype::Execute(TEXT("GraphCatalog"), FString(), CatalogReport);
        }
        TArray<FString> Changes;
        if (NodeForgeGraphCodec::NormalizeDraftText(InText, Preferences.Directory, Catalog, OutText, Changes) && Changes.Num() > 0)
        {
            OutSummary = TEXT("已自动补齐/规范化：") + FString::Join(Changes, TEXT("、")) + TEXT("。");
            return true;
        }
        return false;
    }
    void NormalizeCurrentDraftBeforeAction()
    {
        const FString CurrentText = State().Input.Draft().Text;
        if (CurrentText.TrimStartAndEnd().IsEmpty()) return;
        FString Normalized, Summary;
        if (NormalizeTextForUi(CurrentText, Normalized, Summary) && Normalized != CurrentText)
        {
            Service->EditFromUI(Normalized);
            SyncDraftToView();
            NormalizationSummary=Summary;NormalizationSummaryText=Normalized;
        }
    }
    FReply PasteInput()
    {
        FNodeForgeEditorBusinessScope Guard(*Service);if(!Guard)return FReply::Handled();
        FString Text, Normalized, Summary;
        FPlatformApplicationMisc::ClipboardPaste(Text);
        const bool bChanged = NormalizeTextForUi(Text, Normalized, Summary);
        if (ReplaceInput(bChanged ? Normalized : Text, TEXT("clipboard")) && bChanged)
        {
            State().ResultNotice = Summary;
            NormalizationSummary=Summary;NormalizationSummaryText=Normalized;
        }
        return FReply::Handled();
    }
    FReply RestoreInput()
    {
        FString Error;if(Service->RestoreDraft(Error))SyncDraftToView();else State().ResultNotice=Error;
        return FReply::Handled();
    }
    FReply CopyReadOnly()
    {
        FNodeForgeEditorBusinessScope Guard(*Service);if(!Guard||State().LastReadOnlyData.IsEmpty())return FReply::Handled();
        FPlatformApplicationMisc::ClipboardCopy(*State().LastReadOnlyData);State().ResultNotice=TEXT("完整读取内容已复制。");return FReply::Handled();
    }
    FReply MaterialRules() { return RunTaskRules(TEXT("Material")); }
    FReply BlueprintRules() { return RunTaskRules(TEXT("Blueprint")); }
    FReply OpenUrl(const FString& Url)
    {
        FString Error;FPlatformProcess::LaunchURL(*Url,nullptr,&Error);if(!Error.IsEmpty())State().ResultNotice=TEXT("网页未打开：")+Error;
        return FReply::Handled();
    }
    FReply OpenManual() { return OpenUrl(NodeForgeProductInfo::Manual()); }
    void ShowWindow(const FString& Title,const TSharedRef<SWidget>& Body,const TSharedRef<SWidget>& Footer)
    {
        if(auto Old=DialogWindow.Pin())Old->RequestDestroyWindow();
        auto Window=SNew(SWindow).Title(FText::FromString(Title)).ClientSize(FVector2D(520,360)).SizingRule(ESizingRule::Autosized)
            .SupportsMaximize(false).SupportsMinimize(false)
            [SNew(SBorder).BorderImage(FAppStyle::GetBrush(TEXT("WhiteBrush"))).BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(36,36,36))).Padding(FMargin(10,8))
                [SNew(SVerticalBox)+SVerticalBox::Slot().AutoHeight()[SNew(SBox).WidthOverride(620)[Body]]
                    +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Right).Padding(0,6,0,0)[Footer]]];
        DialogWindow=Window;const auto Parent=FSlateApplication::Get().FindWidgetWindow(AsShared());
        if(Parent)FSlateApplication::Get().AddWindowAsNativeChild(Window,Parent.ToSharedRef());else FSlateApplication::Get().AddWindow(Window);
    }
    FReply CloseDialog() { if(auto Window=DialogWindow.Pin())Window->RequestDestroyWindow();return FReply::Handled(); }
    TWeakPtr<SNodeForgePanel> WeakPanel() { return StaticCastSharedRef<SNodeForgePanel>(AsShared()); }
    FOnClicked WeakClick(TFunction<FReply(SNodeForgePanel&)> Click)
    {
        const auto Weak=WeakPanel();return FOnClicked::CreateLambda([Weak,Click](){const auto P=Weak.Pin();return P?Click(*P):FReply::Handled();});
    }
    TSharedRef<SWidget> DialogButton(const TCHAR* Label,const TCHAR* WidgetTag,const FOnClicked& Click,bool Primary=false,float Width=88)
    {
        return SNew(SBox).MinDesiredWidth(Width).HeightOverride(24)
            [SNew(SButton).Tag(FName(WidgetTag)).ButtonStyle(FAppStyle::Get(),Primary?TEXT("PrimaryButton"):TEXT("Button"))
                .ContentPadding(FMargin(6,2)).Text(FText::FromString(Label)).OnClicked(Click)];
    }
    void ShowReportText(const FString& Title,const FString& Text,const FString& Path)
    {
        const FString Hash=NodeForgePrototype::FileSha256(Path);
        auto Footer=SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth().Padding(0,0,6,0)[DialogButton(TEXT("复制报告"),TEXT("NodeForge.CopyReport"),WeakClick([Text,Path,Hash](SNodeForgePanel& P)
                {FNodeForgeEditorBusinessScope Guard(*P.Service);if(!Guard)return FReply::Handled();
                 FString Actual,Error;if(NodeForgePrototype::FileSha256(Path)!=Hash||!NodeForgeResultView::Read(Path,Actual,Error)||Actual!=Text)
                     {P.State().ResultNotice=TEXT("报告已变化，未复制旧内容。");return FReply::Handled();}
                 FPlatformApplicationMisc::ClipboardCopy(*Actual);return FReply::Handled();}))]
            +SHorizontalBox::Slot().AutoWidth()[DialogButton(TEXT("关闭"),TEXT("NodeForge.DialogClose"),WeakClick([](SNodeForgePanel& P){return P.CloseDialog();}))];
        ShowWindow(Title,SNew(SBox).WidthOverride(620).HeightOverride(240)
            [SNew(SMultiLineEditableTextBox).Tag(TEXT("NodeForge.ReportText")).IsReadOnly(true)
                .Text(FText::FromString(Text)).AutoWrapText(true)],Footer);
    }
    FReply ShowLoadDialog()
    {
        auto Body=SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,6)[SNew(STextBlock).Text(FText::FromString(TEXT("构图文件")))]
            +SVerticalBox::Slot().AutoHeight()
            [SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1)[SNew(SEditableTextBox).IsReadOnly(true).HintText(FText::FromString(TEXT("JSON 文件路径")))]
                +SHorizontalBox::Slot().AutoWidth().Padding(0,0,0,0)
                [SNew(SBox).WidthOverride(26).HeightOverride(24)
                    [SNew(SButton).Tag(TEXT("NodeForge.BrowseFile")).ButtonStyle(&BrowseButtonStyle).ContentPadding(3).ToolTipText(FText::FromString(TEXT("浏览 JSON 文件")))
                        .OnClicked(WeakClick([](SNodeForgePanel& P)
                            {const uint64 Before=P.State().Input.Revision();P.ImportJson();if(P.State().Input.Revision()!=Before)P.CloseDialog();return FReply::Handled();}))
                        [SNew(SImage).Tag(TEXT("NodeForge.BrowseIcon")).Image(FAppStyle::GetBrush(TEXT("Icons.FolderOpen"))).ColorAndOpacity(FLinearColor::White)]]]]
            +SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Right).Padding(0,4,12,0)
            [TextAction(TEXT("载入案例"),TEXT("NodeForge.LoadExample"),WeakClick([](SNodeForgePanel& P){return P.LoadExample();}),[](){return true;})];
        ShowWindow(TEXT("载入构图文件"),Body,DialogButton(TEXT("关闭"),TEXT("NodeForge.DialogClose"),WeakClick([](SNodeForgePanel& P){return P.CloseDialog();})));
        return FReply::Handled();
    }
    FReply LoadExample()
    {
        FNodeForgeEditorBusinessScope Guard(*Service);if(!Guard)return FReply::Handled();
        FString Text,Error,Digest,Catalog;const FString Path=NodeForgePrototype::WorkspaceDirectory()/TEXT("Examples/FirstMaterial.json");
        // Cold sessions must qualify the current native catalog before decoding.
        // Reading the installation metadata alone cannot register a capability.
        const FString CatalogReport=Workspace()/TEXT("Reports/UiRules")/(FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".json"));
        if(NodeForgePrototype::Execute(TEXT("GraphCatalog"),FString(),CatalogReport)!=0)
        {State().LastReportPath=CatalogReport;State().ResultNotice=TEXT("案例未载入：当前原生目录检查失败，请查看报告。");return FReply::Handled();}
        NodeForgeGraphDocument::FGraphDocument Document;
        if(!NodeForgePrototype::ReadInputFile(Path,Text,Digest,Error)||!NodeForgeGraphCodec::DecodeText(Text,Document,Error)
            ||!NodeForgeInstallation::CatalogIdentity(Catalog,Error))
            {State().ResultNotice=TEXT("案例未载入：")+Error;return FReply::Handled();}
        if(Document.CatalogDigest!=Catalog)
            {State().ResultNotice=TEXT("案例目录身份与当前安装不一致；请使用匹配安装包的案例。");return FReply::Handled();}
        Document.Target=NodeForgePrototype::ClassifyTargetPath(Preferences.Directory,Document.AssetType(),TEXT("M_FirstMaterial"));
        Document.RequestId=NodeForgePrototype::NextReadableRequestId(Document.Target);
        if(NodeForgeGraphCodec::EncodeText(Document,Document.WireVersion,Text,Error)&&ReplaceInput(Text,TEXT("example")))
            {State().ResultNotice=TEXT("案例已载入（目标：")+Document.Target+TEXT("，编号：")+Document.RequestId+TEXT("），尚未生成。");CloseDialog();}
        else State().ResultNotice=TEXT("案例未载入：")+Error;
        return FReply::Handled();
    }
    static FString ClientMatchKey(const FNodeForgeClientDefinition& Client)
    {
        return Client.Id.StartsWith(TEXT("custom-")) ? Client.Name : Client.Id;
    }
    FString ClientMatchKeyForId(const FString& ClientId) const
    {
        for(const auto& C:Preferences.Clients())if(C.Id==ClientId)return ClientMatchKey(C);
        return ClientId;
    }
    FString ConnectedClientBadge(const FString& ClientName) const
    {
        const FString PresetId=FNodeForgeEditorControlChannel::MatchPresetClientId(ClientName);
        if(!PresetId.IsEmpty())
        {
            for(const auto& C:Preferences.Clients())if(C.Id==PresetId)return C.Name;
            return PresetId;
        }
        for(const auto& C:Preferences.CustomClients)
            if(FNodeForgeEditorControlChannel::MatchesClientName(ClientName,C.Name))return C.bAiSelfReported?TEXT("AI 自报"):TEXT("自定义");
        return TEXT("未登记");
    }
    FString ClientOnlineToolTip() const
    {
        const auto Channel=NodeForgePanel::GetControlChannel();
        if(!Channel)return TEXT("本工程 AI 控制服务未启用");
        const auto Clients=Channel->ConnectedClients();
        if(Clients.IsEmpty())return TEXT("本工程 AI 控制服务已就绪，当前暂无已连接客户端");
        TArray<FString> Labels;
        for(const auto& Item:Clients)
        {
            const auto Obj=Item.IsValid()?Item->AsObject():nullptr;
            if(!Obj)continue;
            const FString Name=Obj->GetStringField(TEXT("name"));
            const FString Ver=Obj->GetStringField(TEXT("version"));
            Labels.Add(Ver.IsEmpty()?Name:FString::Printf(TEXT("%s (%s)"),*Name,*Ver));
        }
        return FString::Printf(TEXT("已连接 AI 客户端（%d）：%s"),Labels.Num(),*FString::Join(Labels,TEXT("、")));
    }
    FString CurrentClientName() const
    {
        for(const auto& C:Preferences.Clients())if(C.Id==Preferences.Client)return C.Name;
        return TEXT("Codex");
    }
    void RefreshClientIcon()
    {
        if(!CurrentIconBox)return;
        for(const auto& C:Preferences.Clients())if(C.Id==Preferences.Client)
        {CurrentIconBox->SetContent(SNew(SNodeForgeClientIcon).Path(C.IconPath).Letter(C.Name).Size(FVector2D(16,16)));break;}
    }
    void SyncConnectedClients()
    {
        if(!PreferencesLoaded||DialogWindow.IsValid())return;
        const auto Channel=NodeForgePanel::GetControlChannel();
        if(!Channel)return;
        const auto Snapshots=Channel->ConnectedClientSnapshots();
        TArray<FNodeForgeObservedClient> Observed;
        Observed.Reserve(Snapshots.Num());
        for(const auto& Snap:Snapshots)
        {
            FNodeForgeObservedClient Item;
            Item.Id=Snap.Id;Item.Name=Snap.Name;Item.Version=Snap.Version;Item.ConnectedSeq=Snap.ConnectedSeq;
            Observed.Add(MoveTemp(Item));
        }
        if(!ClientSelectionSync.HasObservedStateChanged(Observed))return;
        FNodeForgePanelPreferences Base=Preferences;
        {
            FNodeForgePanelPreferences Disk;FString LoadError;
            if(Disk.Load(LoadError)&&!Disk.Equals(Preferences))
            {
                Base=Disk;
                Preferences=Disk;
                RefreshClientIcon();
            }
        }
        bool bChanged=false;FString Notice;
        ClientSelectionSync.ApplyObservedClients(Observed,Base,bChanged,Notice);
        if(bChanged)
        {
            FString SaveError;
            if(Base.Save(SaveError))
            {
                Preferences=MoveTemp(Base);
                RefreshClientIcon();
            }
            else if(!SaveError.IsEmpty())
            {
                State().ResultNotice=SaveError;
            }
        }
        if(!Notice.IsEmpty())State().ResultNotice=Notice;
    }
    static FString FormatShortLocalTime(const FString& IsoUtc)
    {
        FDateTime ParsedUtc;
        if(!IsoUtc.IsEmpty()&&FDateTime::ParseIso8601(*IsoUtc,ParsedUtc))
        {
            const FTimespan Offset=FDateTime::Now()-FDateTime::UtcNow();
            const FDateTime Local=ParsedUtc+Offset;
            return FString::Printf(TEXT("%02d:%02d:%02d"),Local.GetHour(),Local.GetMinute(),Local.GetSecond());
        }
        return IsoUtc.Len()>=19?IsoUtc.Mid(11,8):FString();
    }
    static bool TryReadLatestPresenceError(FNodeForgeEditorControlChannel::FPresenceErrorInfo& OutInfo)
    {
        NodeForgeInstallation::FBinding Binding;FString Error,UserDirectory;TSharedPtr<FJsonObject> Ai;
        if(!NodeForgeInstallation::Read(Binding,Error)||!NodeForgeInstallation::AiConfiguration(Binding,Ai,UserDirectory,Error))
            return false;
        return FNodeForgeEditorControlChannel::ReadLatestPresenceError(UserDirectory,OutInfo);
    }
    TSharedRef<SWidget> BuildAiMenu()
    {
        auto Menu=SNew(SVerticalBox);
        const auto LiveChannel=NodeForgePanel::GetControlChannel();
        const auto LiveSnapshots=LiveChannel?LiveChannel->ConnectedClientSnapshots():TArray<FNodeForgeEditorControlChannel::FConnectedClientSnapshot>();
        Menu->AddSlot().AutoHeight().Padding(8,6,8,2)
            [SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                [SNew(STextBlock).ColorAndOpacity(FSlateColor::UseSubduedForeground()).Text(FText::FromString(TEXT("当前连接")))]
                +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
                [SNew(STextBlock)
                    .ColorAndOpacity_Lambda([](){const auto Channel=NodeForgePanel::GetControlChannel();
                        return Channel&&Channel->HasAnyConnectedClient()?FSlateColor(FLinearColor::FromSRGBColor(FColor(70,174,118))):FSlateColor::UseSubduedForeground();})
                    .Text_Lambda([](){const auto Channel=NodeForgePanel::GetControlChannel();
                        const int32 Count=Channel?Channel->ConnectedClients().Num():0;
                        return FText::FromString(Count>0?FString::Printf(TEXT("已连接 %d 个"),Count):(Channel?TEXT("服务就绪"):TEXT("服务未启用")));})]];
        if(LiveSnapshots.IsEmpty())
        {
            Menu->AddSlot().AutoHeight().Padding(8,2,8,4)
                [SNew(STextBlock).Tag(TEXT("NodeForge.ConnectedClientsEmpty")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
                    .Text(FText::FromString(LiveChannel?TEXT("当前暂无已连接客户端"):TEXT("本工程服务未启用")))];
        }
        else
        {
            for(const auto& Snap:LiveSnapshots)
            {
                const FString ClientId=Snap.Id;
                const FString Name=Snap.Name;
                const FString Ver=Snap.Version;
                const FString BaseTitle=Ver.IsEmpty()?Name:FString::Printf(TEXT("%s · %s"),*Name,*Ver);
                const FString RoleTag=!Snap.ActiveCallId.IsEmpty()?TEXT(" [执行中]"):(Snap.bIsBusinessOwner?TEXT(" [业务槽]"):TEXT(""));
                const FString DisplayTitle=BaseTitle+RoleTag;
                const FString ConnTime=FormatShortLocalTime(Snap.ConnectedAtUtc);
                const FString SeenTime=FormatShortLocalTime(Snap.LastSeenUtc);
                FString Detail=FString::Printf(TEXT("%s · %s"),*ConnectedClientBadge(Name),*ClientId.Left(8));
                if(!ConnTime.IsEmpty())Detail+=FString::Printf(TEXT(" · 连接 %s"),*ConnTime);
                if(!SeenTime.IsEmpty())Detail+=FString::Printf(TEXT(" · 活跃 %s"),*SeenTime);
                auto InfoBox=SNew(SVerticalBox)
                    +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).AutoWrapText(true).Text(FText::FromString(DisplayTitle))]
                    +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FSlateColor::UseSubduedForeground()).Text(FText::FromString(Detail))];
                if(!Snap.ActiveCallId.IsEmpty())
                {
                    InfoBox->AddSlot().AutoHeight()
                        [SNew(STextBlock).ColorAndOpacity(FSlateColor(FLinearColor::FromSRGBColor(FColor(115,186,255))))
                            .Text(FText::FromString(TEXT("当前调用：")+Snap.ActiveCallId))];
                }
                Menu->AddSlot().AutoHeight().Padding(8,4)
                    [SNew(SHorizontalBox)
                        +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,6,0)
                        [SNew(STextBlock).Text(FText::FromString(TEXT("●"))).ColorAndOpacity_Lambda([ClientId]()
                        {
                            const auto Channel=NodeForgePanel::GetControlChannel();
                            return Channel&&Channel->HasConnectedClientId(ClientId)?FSlateColor(FLinearColor::FromSRGBColor(FColor(70,174,118))):FSlateColor::UseSubduedForeground();
                        })]
                        +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)[InfoBox]
                        +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(8,0,0,0)
                        [SNew(SBox).WidthOverride(88).HeightOverride(24)
                            [SNew(SButton).Tag(FName(TEXT("NodeForge.ConnectedClientDisconnect.")+ClientId))
                                .IsEnabled_Lambda([Weak=WeakPanel(),ClientId]()
                                {
                                    const auto P=Weak.Pin();
                                    const auto Channel=NodeForgePanel::GetControlChannel();
                                    return P&&!P->Service->IsBusy()&&Channel&&Channel->HasConnectedClientId(ClientId);
                                })
                                .Text_Lambda([ClientId]()
                                {
                                    const auto Channel=NodeForgePanel::GetControlChannel();
                                    return FText::FromString(Channel&&Channel->HasConnectedClientId(ClientId)?TEXT("断开"):TEXT("已断开"));
                                })
                                .OnClicked(WeakClick([ClientId](SNodeForgePanel&)
                                {
                                    if(const auto Channel=NodeForgePanel::GetControlChannel())Channel->DisconnectClientById(ClientId);
                                    return FReply::Handled();
                                }))]]];
            }
        }
        FNodeForgeEditorControlChannel::FPresenceErrorInfo LatestErr;
        if(TryReadLatestPresenceError(LatestErr))
        {
            const FString ErrTime=FormatShortLocalTime(LatestErr.ObservedAtUtc);
            const FString Header=ErrTime.IsEmpty()
                ?FString::Printf(TEXT("最近连接诊断（%s）：%s"),*LatestErr.Code,*LatestErr.MessageZh)
                :FString::Printf(TEXT("最近连接诊断（%s · %s）：%s"),*LatestErr.Code,*ErrTime,*LatestErr.MessageZh);
            Menu->AddSlot().AutoHeight().Padding(8,2,8,4)
                [SNew(STextBlock).Tag(TEXT("NodeForge.LatestPresenceError")).AutoWrapText(true)
                    .ColorAndOpacity(FSlateColor(FLinearColor::FromSRGBColor(FColor(235,190,105))))
                    .Text(FText::FromString(Header))];
        }
        if(LiveSnapshots.IsEmpty()&&LiveChannel)
        {
            Menu->AddSlot().AutoHeight().Padding(8,0,8,4)
                [SNew(STextBlock).Tag(TEXT("NodeForge.ReconnectGuidance")).AutoWrapText(true)
                    .ColorAndOpacity(FSlateColor::UseSubduedForeground())
                    .Text(FText::FromString(TEXT("提示：客户端掉线或断开后需重新 connect；若有 pending/unknown 调用请先用原 callId 查询，不做自动重放。")))];
        }
        Menu->AddSlot().AutoHeight().Padding(8,2,8,4)
            [SNew(SHorizontalBox)
                .Visibility_Lambda([Weak=WeakPanel()](){const auto P=Weak.Pin();return P&&P->ClientSelectionSync.IsManuallyLocked()?EVisibility::Visible:EVisibility::Collapsed;})
                +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                [SNew(STextBlock).Tag(TEXT("NodeForge.ManualLockNotice")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
                    .Text(FText::FromString(TEXT("已手动锁定当前选择（断开或重开后恢复自动切换）")))]
                +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(6,0,0,0)
                [TextAction(TEXT("解除锁定"),TEXT("NodeForge.UnlockClientSelection"),WeakClick([](SNodeForgePanel& P){P.ClientSelectionSync.UnlockManualSelection();return FReply::Handled();}),[](){return true;})]];
        Menu->AddSlot().AutoHeight().Padding(8,4)
            [SNew(SBox).HeightOverride(1)[SNew(SBorder).Padding(0).BorderImage(FAppStyle::GetBrush(TEXT("WhiteBrush"))).BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(56,56,56)))]];
        for(const auto& Client:Preferences.Clients())
        {
            const FString MatchKey=ClientMatchKey(Client);
            Menu->AddSlot().AutoHeight().Padding(8,6)
                [SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,6,0)[SNew(SNodeForgeClientIcon).Path(Client.IconPath).Letter(Client.Name)]
                    +SHorizontalBox::Slot().FillWidth(1)
                    [SNew(SButton).Tag(FName(TEXT("NodeForge.ClientSelect.")+Client.Id)).ButtonStyle(FAppStyle::Get(),TEXT("SimpleButton")).ContentPadding(0)
                        .OnClicked(WeakClick([Client](SNodeForgePanel& P){FString Error;if(!P.PreferencesLoaded){P.State().ResultNotice=P.PreferencesError;return FReply::Handled();}
                            FNodeForgePanelPreferences Base=P.Preferences;FNodeForgePanelPreferences Disk;FString LoadError;if(Disk.Load(LoadError)&&!Disk.Equals(P.Preferences))Base=MoveTemp(Disk);
                            Base.Client=Client.Id;
                            if(Base.Save(Error)){P.Preferences=MoveTemp(Base);P.ClientSelectionSync.LockManualSelection(Client.Id);P.RefreshClientIcon();}else P.State().ResultNotice=Error;return FReply::Handled();}))
                        [SNew(SVerticalBox)
                            +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).Text(FText::FromString(Client.bAiSelfReported?Client.Name+TEXT(" [AI 自报]"):Client.Name))]
                            +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).ColorAndOpacity(FSlateColor::UseSubduedForeground()).Text(FText::FromString(Client.Description))]]]
                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(8,0)
                    [SNew(STextBlock)
                        .ColorAndOpacity_Lambda([MatchKey](){const auto Channel=NodeForgePanel::GetControlChannel();
                            return Channel&&Channel->HasConnectedClient(MatchKey)?FSlateColor(FLinearColor::FromSRGBColor(FColor(70,174,118))):FSlateColor::UseSubduedForeground();})
                        .Text_Lambda([MatchKey](){const auto Channel=NodeForgePanel::GetControlChannel();return FText::FromString(
                            Channel&&Channel->HasConnectedClient(MatchKey)?TEXT("已连接"):Channel?TEXT("服务就绪"):TEXT("未连接"));})]
                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
                    [SNew(SBox).WidthOverride(88).HeightOverride(24)
                        [SNew(SButton).Tag(FName(TEXT("NodeForge.ClientAction.")+Client.Id)).IsEnabled_Lambda([Weak=WeakPanel()](){const auto P=Weak.Pin();return P&&!P->Service->IsBusy();})
                            .Text_Lambda([MatchKey](){const auto Channel=NodeForgePanel::GetControlChannel();return FText::FromString(Channel&&Channel->HasConnectedClient(MatchKey)?TEXT("断开"):TEXT("接入配置"));})
                            .OnClicked(WeakClick([Client,MatchKey](SNodeForgePanel& P){const auto Channel=NodeForgePanel::GetControlChannel();
                                if(Channel&&Channel->HasConnectedClient(MatchKey)){Channel->DisconnectClient(MatchKey);return FReply::Handled();}
                                return P.OpenClientSettings(Client.Id);}))]]];
        }
        Menu->AddSlot().AutoHeight().Padding(8,4)
            [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
                +SWrapBox::Slot()[DialogButton(TEXT("自定义客户端"),TEXT("NodeForge.CustomClient"),WeakClick([](SNodeForgePanel& P){return P.OpenClientSettings(TEXT("custom"));}))]
                +SWrapBox::Slot()[DialogButton(TEXT("MCP 设置"),TEXT("NodeForge.McpSettings"),WeakClick([](SNodeForgePanel& P){return P.OpenClientSettings(P.Preferences.Client);}))]];
        return SNew(SBox).WidthOverride(456)[Menu];
    }
    FReply OpenSettings() { return ShowSettings(TEXT("general")); }
    FReply OpenClientSettings(const FString& Client)
    {
        if(AiButton)AiButton->SetIsOpen(false);
        return ShowSettings(Client==TEXT("custom")?TEXT("ai"):TEXT("mcp"),Client);
    }

    FReply ShowSettings(const FString& Page,const FString& ViewingClient=FString())
    {
        SettingsDraft=MakeShared<FNodeForgePanelPreferences>(Preferences);SettingsError=PreferencesError;
        McpViewingClient=ViewingClient.IsEmpty()?Preferences.Client:ViewingClient;
        auto Tabs=SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6));
        for(const auto& Tab:TArray<TPair<FString,FString>>{{TEXT("general"),TEXT("常规")},{TEXT("ai"),TEXT("AI 客户端")},{TEXT("mcp"),TEXT("MCP")},{TEXT("about"),TEXT("关于")}})
            Tabs->AddSlot()[SNew(SBox).WidthOverride(88).HeightOverride(24)
                [SNew(SButton).Tag(FName(TEXT("NodeForge.Settings.")+Tab.Key)).ButtonStyle(FAppStyle::Get(),TEXT("SimpleButton")).ContentPadding(0)
                    .OnClicked(WeakClick([Key=Tab.Key](SNodeForgePanel& P){P.RenderSettings(Key);return FReply::Handled();}))
                    [SNew(SVerticalBox)
                        +SVerticalBox::Slot().FillHeight(1).HAlign(HAlign_Center).VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(Tab.Value))]
                        +SVerticalBox::Slot().AutoHeight()[SNew(SBox).HeightOverride(1)
                            [SNew(SBorder).Padding(0).BorderImage(FAppStyle::GetBrush(TEXT("WhiteBrush")))
                                .BorderBackgroundColor_Lambda([Weak=WeakPanel(),Key=Tab.Key](){const auto P=Weak.Pin();return FLinearColor::FromSRGBColor(P&&P->SettingsPage==Key?FColor(0,112,224):FColor(56,56,56));})]]]]];
        auto Body=SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,8)[Tabs]
            +SVerticalBox::Slot().AutoHeight()[SAssignNew(SettingsContent,SBox).MinDesiredWidth(420)]
            +SVerticalBox::Slot().AutoHeight().Padding(0,6)
            [SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FLinearColor::FromSRGBColor(FColor(242,140,123)))
                .Text_Lambda([Weak=WeakPanel()](){const auto P=Weak.Pin();return FText::FromString(P?P->SettingsError:FString());})];
        auto Footer=SNew(SHorizontalBox)
            +SHorizontalBox::Slot().AutoWidth().Padding(0,0,6,0)[DialogButton(TEXT("取消"),TEXT("NodeForge.SettingsCancel"),WeakClick([](SNodeForgePanel& P){return P.CloseDialog();}))]
            +SHorizontalBox::Slot().AutoWidth().Padding(0,0,6,0)[SNew(SBox).IsEnabled_Lambda([Weak=WeakPanel()](){const auto P=Weak.Pin();return P&&P->PreferencesLoaded&&P->SettingsDraft&&!P->SettingsDraft->Equals(P->Preferences);})
                [DialogButton(TEXT("应用"),TEXT("NodeForge.SettingsApply"),WeakClick([](SNodeForgePanel& P){return P.ApplySettings();}),true)]]
            +SHorizontalBox::Slot().AutoWidth()[DialogButton(TEXT("关闭"),TEXT("NodeForge.SettingsClose"),WeakClick([](SNodeForgePanel& P){return P.CloseDialog();}))];
        RenderSettings(Page);ShowWindow(TEXT("NodeForge 设置"),Body,Footer);return FReply::Handled();
    }
    FReply ApplySettings()
    {
        if(!SettingsDraft||!PreferencesLoaded)return FReply::Handled();
        FNodeForgePanelPreferences Disk;
        if(!Disk.Load(SettingsError)||!Disk.Equals(Preferences))
            {if(SettingsError.IsEmpty())SettingsError=TEXT("设置已在其它窗口更新；当前草稿保留，请关闭后重开核对。");return FReply::Handled();}
        const FString PreviousClient=Preferences.Client;
        if(SettingsDraft->Save(SettingsError))
        {
            Preferences=*SettingsDraft;
            if(Preferences.Client!=PreviousClient)ClientSelectionSync.LockManualSelection(Preferences.Client);
            RefreshClientIcon();
            State().ResultNotice=TEXT("设置已应用。");
        }
        return FReply::Handled();
    }
    void RenderSettings(const FString& Page)
    {
        if(!SettingsContent||!SettingsDraft)return;
        SettingsPage=Page;
        auto Content=SNew(SVerticalBox);
        if(Page==TEXT("about"))
        {
            const auto Plugin=IPluginManager::Get().FindPlugin(TEXT("NodeForge"));
            Content->AddSlot().AutoHeight().Padding(0,4,0,8)
                [SNew(SHorizontalBox)+SHorizontalBox::Slot().AutoWidth().Padding(0,0,9,0)[SNew(SNodeForgeClientIcon).Path(Brand->GetResourceName().ToString()).Size(FVector2D(23,23))]
                    +SHorizontalBox::Slot().AutoWidth()[SNew(SNodeForgeClientIcon).Path(Wordmark->GetResourceName().ToString()).Size(FVector2D(176,25))]];
            Content->AddSlot().AutoHeight()[SNew(STextBlock).Tag(TEXT("NodeForge.AboutName")).Text(FText::FromString(NodeForgeProductInfo::Name()))];
            Content->AddSlot().AutoHeight().Padding(0,6)[SNew(STextBlock).AutoWrapText(true).Text(FText::FromString(NodeForgeProductInfo::Description()))];
            Content->AddSlot().AutoHeight()[SNew(STextBlock).Tag(TEXT("NodeForge.AboutVersion")).Text(FText::FromString(TEXT("版本：")+(Plugin?Plugin->GetDescriptor().VersionName:TEXT("不可读"))))];
            Content->AddSlot().AutoHeight().Padding(0,6)
                [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(12,4))
                    +SWrapBox::Slot()[TextAction(TEXT("官网"),TEXT("NodeForge.AboutWebsite"),WeakClick([](SNodeForgePanel& P){return P.OpenUrl(NodeForgeProductInfo::Website());}),[](){return true;})]
                    +SWrapBox::Slot()[TextAction(TEXT("GitHub 项目"),TEXT("NodeForge.AboutGithub"),WeakClick([](SNodeForgePanel& P){return P.OpenUrl(NodeForgeProductInfo::Repository());}),[](){return true;})]];
        }
        else if(Page==TEXT("general"))
        {
            Content->AddSlot().AutoHeight()
                [SNew(SHorizontalBox)+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0,0,8,0)
                    [SNew(SBox).WidthOverride(108)[SNew(STextBlock).Text(FText::FromString(TEXT("默认目录")))]]
                    +SHorizontalBox::Slot().FillWidth(1)
                    [SAssignNew(SettingsDirectoryBox,SEditableTextBox).Tag(TEXT("NodeForge.SettingsDirectory")).Text(FText::FromString(SettingsDraft->Directory))
                        .OnTextChanged_Lambda([Weak=WeakPanel()](const FText& Text){if(auto P=Weak.Pin())if(P->SettingsDraft){P->SettingsDraft->Directory=Text.ToString();P->SettingsError.Empty();}})]
                    +SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(4,0,0,0)
                    [SNew(SBox).WidthOverride(26).HeightOverride(24)
                        [SNew(SButton).Tag(TEXT("NodeForge.BrowseDirectory")).ButtonStyle(&BrowseButtonStyle).ContentPadding(3)
                            .ToolTipText(FText::FromString(TEXT("展开/收起目录树选择器")))
                            .OnClicked(WeakClick([](SNodeForgePanel& P){P.bShowDirectoryPicker=!P.bShowDirectoryPicker;P.RenderSettings(TEXT("general"));return FReply::Handled();}))
                            [SNew(SImage).Image(FAppStyle::GetBrush(TEXT("Icons.FolderOpen"))).ColorAndOpacity(FLinearColor::White)]]]];
            Content->AddSlot().AutoHeight().Padding(0,6,0,2)
                [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(8,4))
                    +SWrapBox::Slot()[DialogButton(TEXT("路径选择器"),TEXT("NodeForge.TogglePathPicker"),WeakClick([](SNodeForgePanel& P){P.bShowDirectoryPicker=!P.bShowDirectoryPicker;P.RenderSettings(TEXT("general"));return FReply::Handled();}),false,96)]
                    +SWrapBox::Slot()[DialogButton(TEXT("使用当前选中目录"),TEXT("NodeForge.UseSelectedDirectory"),WeakClick([](SNodeForgePanel& P)
                    {
                        if(!P.SettingsDraft)return FReply::Handled();
                        TArray<FString> SelectedFolders;
                        auto& CB=FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get();
                        CB.GetSelectedPathViewFolders(SelectedFolders);
                        if(SelectedFolders.IsEmpty())CB.GetSelectedFolders(SelectedFolders);
                        FString Chosen;
                        for(const FString& Folder:SelectedFolders)
                        {
                            FString Internal;
                            if(IContentBrowserDataModule::Get().GetSubsystem()->TryConvertVirtualPath(Folder,Internal)!=EContentBrowserPathType::Internal)Internal=Folder;
                            if(Internal==TEXT("/Game")||Internal.StartsWith(TEXT("/Game/"))){Chosen=Internal;break;}
                        }
                        if(Chosen.IsEmpty()){TArray<FAssetData> SelectedAssets;CB.GetSelectedAssets(SelectedAssets);for(const FAssetData& A:SelectedAssets)if(A.PackagePath.ToString().StartsWith(TEXT("/Game"))){Chosen=A.PackagePath.ToString();break;}}
                        if(Chosen.IsEmpty()){P.SettingsError=TEXT("请先在内容浏览器中选中一个 /Game 目录或资产。");return FReply::Handled();}
                        P.SettingsDraft->Directory=NodeForgePrototype::NormalizeDirectoryPath(Chosen);
                        P.SettingsError.Empty();
                        if(P.SettingsDirectoryBox)P.SettingsDirectoryBox->SetText(FText::FromString(P.SettingsDraft->Directory));
                        return FReply::Handled();
                    }),false,136)]
                    +SWrapBox::Slot()[DialogButton(TEXT("恢复 /Game/NodeForge"),TEXT("NodeForge.ResetDefaultDirectory"),WeakClick([](SNodeForgePanel& P)
                    {
                        if(!P.SettingsDraft)return FReply::Handled();
                        P.SettingsDraft->Directory=TEXT("/Game/NodeForge");
                        P.SettingsError.Empty();
                        if(P.SettingsDirectoryBox)P.SettingsDirectoryBox->SetText(FText::FromString(P.SettingsDraft->Directory));
                        return FReply::Handled();
                    }),false,148)]];
            if(bShowDirectoryPicker)
            {
                FPathPickerConfig PickerConfig;
                PickerConfig.DefaultPath=NodeForgePrototype::NormalizeDirectoryPath(SettingsDraft->Directory);
                PickerConfig.bAllowContextMenu=false;
                PickerConfig.bFocusSearchBoxWhenOpened=false;
                PickerConfig.OnPathSelected=FOnPathSelected::CreateLambda([Weak=WeakPanel()](const FString& NewPath)
                {
                    if(auto P=Weak.Pin())if(P->SettingsDraft&&NewPath.StartsWith(TEXT("/Game")))
                    {
                        P->SettingsDraft->Directory=NodeForgePrototype::NormalizeDirectoryPath(NewPath);
                        P->SettingsError.Empty();
                        if(P->SettingsDirectoryBox)P->SettingsDirectoryBox->SetText(FText::FromString(P->SettingsDraft->Directory));
                    }
                });
                Content->AddSlot().AutoHeight().Padding(0,4)
                    [SNew(SBox).HeightOverride(170)
                        [SNew(SBorder).BorderImage(FAppStyle::GetBrush(TEXT("ToolPanel.GroupBorder"))).Padding(4)
                            [FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().CreatePathPicker(PickerConfig)]]];
            }
            Content->AddSlot().AutoHeight().Padding(0,6)[SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FSlateColor::UseSubduedForeground())
                .Text(FText::FromString(TEXT("支持直接手动输入 /Game/... 路径或通过上方路径选择器点选。生成时自动归类至 <默认目录>/Materials/<材质名>/（含材质与对应材质实例）与 <默认目录>/Blueprints/<蓝图名>/。")))];
        }
        else if(Page==TEXT("ai"))
        {
            EditingClientId.Empty();
            Content->AddSlot().AutoHeight()[SNew(STextBlock).Text(FText::FromString(FString::Printf(TEXT("当前客户端（自定义 %d / 32）"),SettingsDraft->CustomClients.Num())))];
            if(SettingsDraft->CustomClients.Num()>=32)
            {
                Content->AddSlot().AutoHeight().Padding(0,4)
                    [SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FLinearColor::FromSRGBColor(FColor(242,140,123)))
                        .Text(FText::FromString(TEXT("已达自定义客户端上限（32/32），请先删除不再使用的条目再添加或接入新客户端。")))];
            }
            for(const auto& C:SettingsDraft->Clients())
            {
                const bool bIsCustom=C.Id.StartsWith(TEXT("custom-"));
                auto Row=SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
                    [SNew(SButton).Tag(FName(TEXT("NodeForge.Client.")+C.Id)).ButtonStyle(FAppStyle::Get(),TEXT("SimpleButton"))
                        .OnClicked(WeakClick([C](SNodeForgePanel& P){P.SettingsDraft->Client=C.Id;return FReply::Handled();}))
                        [SNew(SVerticalBox)
                            +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).Text_Lambda([Weak=WeakPanel(),C](){const auto P=Weak.Pin();const FString Mark=P&&P->SettingsDraft&&P->SettingsDraft->Client==C.Id?TEXT("● "):TEXT("○ ");return FText::FromString(Mark+(C.bAiSelfReported?C.Name+TEXT(" [AI 自报]"):C.Name));})]
                            +SVerticalBox::Slot().AutoHeight()[SNew(STextBlock).ColorAndOpacity(FSlateColor::UseSubduedForeground()).Text(FText::FromString(C.Description))]]];
                if(bIsCustom)
                {
                    Row->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(6,0,0,0)
                        [DialogButton(TEXT("编辑"),*(TEXT("NodeForge.EditClient.")+C.Id),WeakClick([Id=C.Id](SNodeForgePanel& P){P.RenderClientEditor(false,Id);return FReply::Handled();}),false,56)];
                    Row->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(4,0,0,0)
                        [DialogButton(TEXT("删除"),*(TEXT("NodeForge.DeleteClient.")+C.Id),WeakClick([Id=C.Id](SNodeForgePanel& P)
                        {
                            if(P.SettingsDraft&&P.SettingsDraft->RemoveCustomClient(Id,P.SettingsError)){P.SettingsError.Empty();P.RenderSettings(TEXT("ai"));}
                            return FReply::Handled();
                        }),false,56)];
                }
                Content->AddSlot().AutoHeight().Padding(0,3)[Row];
            }
            Content->AddSlot().AutoHeight().Padding(0,6)
                [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
                    +SWrapBox::Slot()[DialogButton(TEXT("添加客户端"),TEXT("NodeForge.AddClient"),WeakClick([](SNodeForgePanel& P){P.RenderClientEditor(false);return FReply::Handled();}))]
                    +SWrapBox::Slot()[DialogButton(TEXT("导入信息"),TEXT("NodeForge.ImportClient"),WeakClick([](SNodeForgePanel& P){P.RenderClientEditor(true);return FReply::Handled();}))]];
        }
        else if(Page==TEXT("mcp"))
        {
            NodeForgeInstallation::FBinding Binding;FString Error,UserDirectory;TSharedPtr<FJsonObject> Configuration;
            const bool Bound=NodeForgeInstallation::Read(Binding,Error);
            const bool Enabled=Bound&&NodeForgeInstallation::AiConfiguration(Binding,Configuration,UserDirectory,Error);
            const FString Python=Binding.InstallationRoot/TEXT("Tools/NodeForgeMcp/Runtime/python.exe"),Launcher=Binding.InstallationRoot/TEXT("Scripts/NodeForgeAiLaunch.py");
            const bool Installed=Bound&&IFileManager::Get().FileExists(*Python)&&IFileManager::Get().FileExists(*Launcher);
            auto JsonString=[](const FString& Value){FString Text;auto Json=MakeShared<FJsonObject>();Json->SetStringField(TEXT("v"),Value);
                FJsonSerializer::Serialize(Json,TJsonWriterFactory<TCHAR,TCondensedJsonPrintPolicy<TCHAR>>::Create(&Text));return Text.Mid(5,Text.Len()-6);};
            FString Config;
            if(Installed)
            {
                if(McpViewingClient==TEXT("codex"))Config=TEXT("[mcp_servers.NodeForge]\ncommand = ")+JsonString(Python)+TEXT("\nargs = [")+JsonString(Launcher)+TEXT("]\ncwd = ")+JsonString(Binding.InstallationRoot);
                else {auto Server=MakeShared<FJsonObject>();Server->SetStringField(TEXT("command"),Python);Server->SetArrayField(TEXT("args"),{MakeShared<FJsonValueString>(Launcher)});Server->SetStringField(TEXT("cwd"),Binding.InstallationRoot);
                    auto Servers=MakeShared<FJsonObject>();Servers->SetObjectField(TEXT("NodeForge"),Server);auto Whole=MakeShared<FJsonObject>();Whole->SetObjectField(TEXT("mcpServers"),Servers);FJsonSerializer::Serialize(Whole,TJsonWriterFactory<>::Create(&Config));}
            }
            Content->AddSlot().AutoHeight()[SNew(STextBlock).AutoWrapText(true).Text(FText::FromString(!Installed?TEXT("当前安装尚无可用 AI 配套配置，请按接入流程补装。"):Enabled?TEXT("配套安装已启用。配置完成与实际客户端在线分别显示。"):TEXT("配套文件存在，但当前用户未启用；请完成一次 AI 接入。")))];
            const FString ViewingMatchKey=ClientMatchKeyForId(McpViewingClient);
            Content->AddSlot().AutoHeight().Padding(0,6)
                [SNew(STextBlock).AutoWrapText(true)
                    .ColorAndOpacity_Lambda([ViewingMatchKey](){const auto Channel=NodeForgePanel::GetControlChannel();
                        return Channel&&Channel->HasConnectedClient(ViewingMatchKey)?FSlateColor(FLinearColor::FromSRGBColor(FColor(70,174,118))):FSlateColor::UseSubduedForeground();})
                    .Text_Lambda([ViewingMatchKey]()
                    {
                        const auto Channel=NodeForgePanel::GetControlChannel();
                        if(!Channel)return FText::FromString(TEXT("状态：本工程服务未启用。"));
                        if(Channel->HasConnectedClient(ViewingMatchKey))return FText::FromString(TEXT("状态：已连接（已通过握手识别）。"));
                        if(Channel->HasAnyConnectedClient())return FText::FromString(TEXT("状态：当前客户端未连接（其它客户端在线中，可在面板顶部 AI 菜单查看）。"));
                        return FText::FromString(TEXT("状态：服务就绪，等待客户端接入。"));
                    })];
            if(Installed)Content->AddSlot().AutoHeight().Padding(0,6)
                [SNew(SBox).HeightOverride(160)[SNew(SMultiLineEditableTextBox).Tag(TEXT("NodeForge.McpConfigText")).IsReadOnly(true).Text(FText::FromString(Config))]];
            Content->AddSlot().AutoHeight().Padding(0,6)
                [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
                    +SWrapBox::Slot()[SNew(SBox).IsEnabled(Installed)[DialogButton(TEXT("复制配置"),TEXT("NodeForge.CopyMcpConfig"),WeakClick([Config](SNodeForgePanel&){FPlatformApplicationMisc::ClipboardCopy(*Config);return FReply::Handled();}))]]
                    +SWrapBox::Slot()[DialogButton(TEXT("接入流程"),TEXT("NodeForge.AiGuide"),WeakClick([](SNodeForgePanel& P){return P.OpenUrl(NodeForgeProductInfo::AiGuide());}))]
                    +SWrapBox::Slot()[SNew(SBox).IsEnabled(Enabled)[DialogButton(TEXT("启用服务"),TEXT("NodeForge.AiStart"),WeakClick([](SNodeForgePanel& P){NodeForgeInstallation::OnReady().Broadcast();P.State().ResultNotice=NodeForgePanel::GetControlChannel().IsValid()?TEXT("本工程服务已启用；客户端在线另按握手确认。"):TEXT("服务未启用，请查看实际安装状态。");return FReply::Handled();}))]]
                    +SWrapBox::Slot()[SNew(SBox).IsEnabled_Lambda([](){return NodeForgePanel::GetControlChannel().IsValid();})
                        [DialogButton(TEXT("停止本工程服务"),TEXT("NodeForge.AiStop"),WeakClick([](SNodeForgePanel&){if(auto Channel=NodeForgePanel::GetControlChannel())Channel->RequestStop();return FReply::Handled();}),false,144)]]];
            Content->AddSlot().AutoHeight().Padding(0,6)[SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FSlateColor::UseSubduedForeground())
                .Text(FText::FromString(TEXT("停止服务会结束本工程的全部 AI 会话；其它工程保持。选择客户端不表示已连接。客户端掉线或断开后需重新 connect；若有 pending/unknown 调用请先用原 callId 查询，不做自动重放。")))];
            FNodeForgeEditorControlChannel::FPresenceErrorInfo McpErr;
            if(TryReadLatestPresenceError(McpErr))
            {
                const FString ErrTime=FormatShortLocalTime(McpErr.ObservedAtUtc);
                Content->AddSlot().AutoHeight().Padding(0,4)
                    [SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(FSlateColor(FLinearColor::FromSRGBColor(FColor(235,190,105))))
                        .Text(FText::FromString(ErrTime.IsEmpty()
                            ?FString::Printf(TEXT("最近连接诊断（%s）：%s"),*McpErr.Code,*McpErr.MessageZh)
                            :FString::Printf(TEXT("最近连接诊断（%s · %s）：%s"),*McpErr.Code,*ErrTime,*McpErr.MessageZh)))];
            }
        }
        SettingsContent->SetContent(Content);
    }
    void RenderClientEditor(bool Importing,const FString& InEditingClientId=FString())
    {
        ClientNameBox.Reset();ClientDetailBox.Reset();ClientImportBox.Reset();ClientIconPath.Empty();ClientIconPng.Empty();
        EditingClientId=Importing?FString():InEditingClientId;
        FString InitialName,InitialDesc;
        if(!EditingClientId.IsEmpty()&&SettingsDraft)
        {
            for(const auto& C:SettingsDraft->CustomClients)if(C.Id==EditingClientId)
            {
                InitialName=C.Name;InitialDesc=C.Description;
                if(!C.IconPath.IsEmpty())ClientIconPath=FPaths::GetCleanFilename(C.IconPath);
                break;
            }
        }
        auto Content=SNew(SVerticalBox);
        if(Importing)Content->AddSlot().AutoHeight()
            [SNew(SBox).HeightOverride(140)[SAssignNew(ClientImportBox,SMultiLineEditableTextBox).Tag(TEXT("NodeForge.ClientImport"))
                .HintText(FText::FromString(TEXT("{\"name\":\"我的 AI\",\"description\":\"自定义客户端\"}")))]];
        else
        {
            Content->AddSlot().AutoHeight()[SNew(STextBlock).Text(FText::FromString(TEXT("显示名称")))];
            Content->AddSlot().AutoHeight().Padding(0,4,0,6)[SAssignNew(ClientNameBox,SEditableTextBox).Tag(TEXT("NodeForge.ClientName")).Text(FText::FromString(InitialName))];
            Content->AddSlot().AutoHeight()[SNew(STextBlock).Text(FText::FromString(TEXT("客户端说明")))];
            Content->AddSlot().AutoHeight().Padding(0,4,0,6)[SAssignNew(ClientDetailBox,SEditableTextBox).Tag(TEXT("NodeForge.ClientDescription")).Text(FText::FromString(InitialDesc))];
            Content->AddSlot().AutoHeight().HAlign(HAlign_Left)[DialogButton(TEXT("浏览图标"),TEXT("NodeForge.ClientIconBrowse"),WeakClick([](SNodeForgePanel& P){return P.BrowseClientIcon();}))];
            Content->AddSlot().AutoHeight()[SNew(STextBlock).AutoWrapText(true).Text_Lambda([Weak=WeakPanel()](){const auto P=Weak.Pin();return FText::FromString(P?P->ClientIconPath:FString());})];
        }
        const bool bEditing=!EditingClientId.IsEmpty();
        Content->AddSlot().AutoHeight().Padding(0,8)
            [SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(6,6))
                +SWrapBox::Slot()[DialogButton(TEXT("返回"),TEXT("NodeForge.ClientReturn"),WeakClick([](SNodeForgePanel& P){P.EditingClientId.Empty();P.RenderSettings(TEXT("ai"));return FReply::Handled();}))]
                +SWrapBox::Slot()[DialogButton(bEditing?TEXT("保存修改"):TEXT("添加"),bEditing?TEXT("NodeForge.ClientSave"):TEXT("NodeForge.ClientAdd"),
                    WeakClick([Importing,bEditing](SNodeForgePanel& P){return bEditing?P.SaveEditedClient():P.AddClient(Importing);}),true)]];
        SettingsContent->SetContent(Content);
    }
    FReply SaveEditedClient()
    {
        if(!SettingsDraft||EditingClientId.IsEmpty()||!ClientNameBox||!ClientDetailBox)return FReply::Handled();
        if(!SettingsDraft->UpdateCustomClient(EditingClientId,ClientNameBox->GetText().ToString(),ClientDetailBox->GetText().ToString(),ClientIconPng,!ClientIconPng.IsEmpty(),SettingsError))
            return FReply::Handled();
        SettingsError.Empty();
        EditingClientId.Empty();
        RenderSettings(TEXT("ai"));
        return FReply::Handled();
    }
    FReply BrowseClientIcon()
    {
        auto Desktop=FDesktopPlatformModule::TryGet();if(!Desktop)return FReply::Handled();TArray<FString> Files;
        if(Desktop->OpenFileDialog(FSlateApplication::Get().FindBestParentWindowHandleForDialogs(DialogWindow.Pin()),TEXT("选择客户端图标"),FString(),FString(),
            TEXT("图像 (*.png;*.jpg;*.jpeg;*.webp)|*.png;*.jpg;*.jpeg;*.webp"),EFileDialogFlags::None,Files)&&Files.Num()==1)
        {
            TArray<uint8> Bytes;
            if(IFileManager::Get().FileSize(*Files[0])<=0||IFileManager::Get().FileSize(*Files[0])>204800||!FFileHelper::LoadFileToArray(Bytes,*Files[0]))SettingsError=TEXT("图标应为不超过200 KB的可读图像。");
            else if(FNodeForgePanelPreferences::DecodeIcon(Bytes,ClientIconPng,SettingsError))ClientIconPath=FPaths::GetCleanFilename(Files[0]);
        }
        return FReply::Handled();
    }
    FReply AddClient(bool Importing)
    {
        if(!SettingsDraft)return FReply::Handled();FNodeForgeClientDefinition Client;
        Client.Id=TEXT("custom-")+FGuid::NewGuid().ToString(EGuidFormats::Digits);Client.PendingIconPng=ClientIconPng;
        if(Importing)
        {
            TSharedPtr<FJsonObject> Object;const FString Text=ClientImportBox->GetText().ToString();
            if(FTCHARToUTF8(*Text).Length()>307200||!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Object)||!Object
                ||!Object->TryGetStringField(TEXT("name"),Client.Name))
                {SettingsError=TEXT("请输入含name字段的有效客户端JSON，最多300 KiB。");return FReply::Handled();}
            Object->TryGetStringField(TEXT("description"),Client.Description);
            if(Object->HasField(TEXT("icon")))
            {
                FString Data;TArray<uint8> Bytes;
                if(!Object->TryGetStringField(TEXT("icon"),Data)
                    ||!(Data.StartsWith(TEXT("data:image/png;base64,"))||Data.StartsWith(TEXT("data:image/jpeg;base64,"))||Data.StartsWith(TEXT("data:image/webp;base64,"))))
                    {SettingsError=TEXT("图标需要PNG、JPEG或WebP的base64数据URI。");return FReply::Handled();}
                int32 Comma=INDEX_NONE;Data.FindChar(',',Comma);
                if(!FBase64::Decode(Data.Mid(Comma+1),Bytes)||!FNodeForgePanelPreferences::DecodeIcon(Bytes,Client.PendingIconPng,SettingsError))
                    {if(SettingsError.IsEmpty())SettingsError=TEXT("图标base64无效。");return FReply::Handled();}
            }
        }
        else {Client.Name=ClientNameBox->GetText().ToString();Client.Description=ClientDetailBox->GetText().ToString();}
        Client.Name=Client.Name.TrimStartAndEnd();if(Client.Description.IsEmpty())Client.Description=TEXT("自定义客户端");
        auto Candidate=*SettingsDraft;Candidate.CustomClients.Add(Client);Candidate.Client=Client.Id;
        if(!Candidate.Validate(SettingsError))return FReply::Handled();*SettingsDraft=MoveTemp(Candidate);RenderSettings(TEXT("ai"));return FReply::Handled();
    }

    FNodeForgeEditorState& State() const { return Service->MutableState(); }
    void SyncDraftToView()
    {
        if(!PasteBox || DisplayedRevision == State().Input.Revision()) return;
        TGuardValue<bool> Guard(bSyncingInput, true);
        PasteBox->SetText(FText::FromString(State().Input.Draft().Text));
        DisplayedRevision = State().Input.Revision();
    }
    void DraftChanged(const FText& Text)
    {
        if(!bSyncingInput) Service->EditFromUI(Text.ToString());
        DisplayedRevision = Text.ToString() == State().Input.Draft().Text ? State().Input.Revision() : MAX_uint64;
    }
    bool ReplaceInput(const FString& Text,const FString& Origin,const FString& SourcePath=FString(),const FString& SourceDigest=FString())
    {
        FString Error;
        if(!Service->ReplaceFromUIWhileBusy(Text,Origin,SourcePath,SourceDigest,Error)){State().ResultNotice=Error;return false;}
        PasteBox->SetText(FText::FromString(State().Input.Draft().Text));
        return true;
    }
    bool ResultIsStale() const { return State().bResultInputBound && State().ResultRevision!=State().Input.Revision(); }
    bool SaveDraftSnapshot(FString& Path,FString& Hash,FString& Error)
    { return Service->SaveDraftSnapshot(Path,Hash,Error); }
    FString Workspace() const
    {
        return NodeForgeInstallation::StateDirectory();
    }
    bool HasReport() const
    {
        return !State().LastReportPath.IsEmpty() && IFileManager::Get().FileExists(*State().LastReportPath);
    }
    void ResetResult(bool InputBound=false,bool Relayout=false) { Service->ResetResult(InputBound,Relayout); }
    bool ReadCurrentReport(TSharedPtr<FJsonObject>& Report,FString* Original=nullptr) { return Service->ReadCurrentReport(Report,Original); }
    FReply InspectSelectedResource()
    {
        if(Service->IsBusy()) return FReply::Handled();
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        ResetResult();
        TArray<FAssetData> Selected;
        FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().GetSelectedAssets(Selected);
        State().LastReportPath=Workspace()/TEXT("Reports/UiRules")/(FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".json"));
        FString Error;
        const int32 Code=NodeForgePanel::InspectSelection(Selected,State().LastReportPath,Error);
        if(Code<0) {State().ResultText=TEXT("只读检查未执行：")+Error;State().LastReportPath.Empty();return FReply::Handled();}
        return ShowReadOnlyResult(Code);
    }
    FReply CopySelectedResourcesForAi()
    {
        if(Service->IsBusy()) return FReply::Handled();
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        TArray<FAssetData> Selected;
        FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().GetSelectedAssets(Selected);
        if (Selected.IsEmpty())
        {
            State().ResultNotice = TEXT("请先在 UE 内容浏览器中选中一个或多个贴图、材质或材质函数。");
            return FReply::Handled();
        }
        TArray<FString> Lines;
        Lines.Add(TEXT("以下是当前 UE 工程中选中的可用资源（编写 NodeForge JSON 时请直接使用以下 objectPath，母材质与材质函数的 SHA256 可省略由插件自动补齐）："));
        for (const FAssetData& Data : Selected)
        {
            if (!Data.IsValid()) continue;
            const FString ClassName = Data.AssetClassPath.GetAssetName().ToString();
            const FString ObjPath = Data.GetObjectPathString();
            Lines.Add(FString::Printf(TEXT("- [%s] %s: \"%s\""), *ClassName, *Data.AssetName.ToString(), *ObjPath));
        }
        const FString Out = FString::Join(Lines, TEXT("\n"));
        FPlatformApplicationMisc::ClipboardCopy(*Out);
        State().LastReadOnlyData = Out;
        State().ResultNotice = FString::Printf(TEXT("✓ 已复制 %d 个选中资源的路径信息，可直接粘贴发给 AI。"), Selected.Num());
        return FReply::Handled();
    }
    FReply CopyErrorForAi()
    {
        if (Service->IsBusy() || !HasReport()) return FReply::Handled();
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        TSharedPtr<FJsonObject> Report;
        FString Raw;
        if (!ReadCurrentReport(Report, &Raw) || !Report.IsValid())
        {
            State().ResultNotice = TEXT("无法读取当前报告。");
            return FReply::Handled();
        }
        FString FailedStage, ErrorCode, NextAction, AssetPath, RequestId;
        Report->TryGetStringField(TEXT("failedStage"), FailedStage);
        Report->TryGetStringField(TEXT("errorCode"), ErrorCode);
        Report->TryGetStringField(TEXT("nextAction"), NextAction);
        Report->TryGetStringField(TEXT("assetPath"), AssetPath);
        Report->TryGetStringField(TEXT("requestId"), RequestId);
        TArray<FString> Lines;
        Lines.Add(TEXT("刚才生成的 NodeForge JSON 检查/生成未通过，请根据以下精确报错与合法引脚/属性清单修正并输出完整 JSON："));
        if (!AssetPath.IsEmpty()) Lines.Add(TEXT("- 目标路径：") + AssetPath);
        if (!FailedStage.IsEmpty() || !ErrorCode.IsEmpty())
            Lines.Add(FString::Printf(TEXT("- 失败阶段：%s (%s)"), *(FailedStage.IsEmpty() ? TEXT("validation") : FailedStage), *(ErrorCode.IsEmpty() ? TEXT("rejected") : ErrorCode)));
        if (!NextAction.IsEmpty()) Lines.Add(TEXT("- 错误诊断与合法候选：") + NextAction);
        const FString Prompt = FString::Join(Lines, TEXT("\n"));
        FPlatformApplicationMisc::ClipboardCopy(*Prompt);
        State().ResultNotice = TEXT("✓ 已复制报错诊断与合法引脚提示，可直接粘贴发给 AI 修正。");
        return FReply::Handled();
    }
    FReply RunReadOnly()
    {
        Service->QueryFromUI(TEXT("catalog.get"), MakeShared<FJsonObject>());
        return FReply::Handled();
    }
    FReply ExportSelectedGraph()
    {
        if(Service->IsBusy())return FReply::Handled();FNodeForgeEditorBusinessScope Guard(*Service);if(!Guard)return FReply::Handled();
        const uint64 ExpectedRevision=State().Input.Revision();ResetResult();
        TArray<FAssetData> Selected;FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().GetSelectedAssets(Selected);
        const FString ExportReport=Workspace()/TEXT("Reports/UiRules")/(FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".json"));
        State().LastReportPath=ExportReport;
        FString Error;const int32 Code=NodeForgePanel::ExportSelection(Selected,ExportReport,Error);
        if(Code<0)
        {
            if(State().Input.Revision()==ExpectedRevision)State().LastExportReportPath.Empty();
            State().ResultText=TEXT("构图导出未执行：")+Error;State().LastReportPath.Empty();return FReply::Handled();
        }
        TSharedPtr<FJsonObject> Report;
        if(!ReadCurrentReport(Report))return FReply::Handled();
        FString Status,Text;Report->TryGetStringField(TEXT("operationStatus"),Status);
        if(Code==0 && Status==TEXT("passed") && Report->TryGetStringField(TEXT("exportedRequestText"),Text))
        {
            if(!Service->CommitExportFromUI(Text,ExportReport,NodeForgePrototype::FileSha256(ExportReport),ExpectedRevision,Error))
            {State().ResultNotice=TEXT("导出结果已保留，但未载入草稿：")+Error;return FReply::Handled();}
            State().LastReadOnlyData=Text;SyncDraftToView();
            State().ResultNotice=TEXT("原导出JSON及来源已载入。可编辑同来源草稿、预览差异，再单独生成新资产。");
            return FReply::Handled();
        }
        if(State().Input.Revision()==ExpectedRevision)State().LastExportReportPath.Empty();
        State().ResultNotice=Code==5?TEXT("导出结果未知；保留原报告，停止依赖操作。") :TEXT("本次没有可用导出结果，当前稿的旧预览基线已失效。");
        return FReply::Handled();
    }

    FReply PreviewGraph()
    {
        const int32 Code=Service->PreviewFromUI();
        if(Code!=5&&HasReport())
        {
            FString Text,Error;
            if(NodeForgeResultView::Read(State().LastReportPath,Text,Error))ShowReportText(TEXT("构图差异"),Text,State().LastReportPath);
            else State().ResultNotice=Error;
        }
        return FReply::Handled();
    }
    FReply PreflightGraph()
    {
        if(Service->IsBusy())return FReply::Handled();
        NormalizeCurrentDraftBeforeAction();
        Service->PreflightFromUI();
        return FReply::Handled();
    }
    FReply RunTaskRules(const FString& Kind)
    {
        auto Config=MakeShared<FJsonObject>();Config->SetStringField(TEXT("assetKind"),Kind);
        Config->SetStringField(TEXT("query"),RuleQueryBox->GetText().ToString());
        Service->QueryFromUI(TEXT("rules.query"),Config);
        return FReply::Handled();
    }
    FReply ShowReadOnlyResult(int32 Code)
    {
        FString Json,Status;TSharedPtr<FJsonObject> Report;
        State().LastAssetPath.Empty();State().LastReadOnlyData.Empty();
        if(!ReadCurrentReport(Report,&Json))return FReply::Handled();
        if(Code!=0 || !Report->TryGetStringField(TEXT("operationStatus"),Status) || Status!=TEXT("passed"))
        {
            State().ResultNotice=FString::Printf(TEXT("本次只读操作未成功（返回码 %d），未保留旧读取内容。"),Code);
            return FReply::Handled();
        }
        State().LastReadOnlyData=MoveTemp(Json);
        State().ResultNotice=TEXT("完整规则或签名可通过“复制读取内容”交给 AI；规则和报告不是构图输入。");
        return FReply::Handled();
    }
    FReply ImportPaste()
    {
        if(Service->IsBusy())return FReply::Handled();
        NormalizeCurrentDraftBeforeAction();
        Service->GenerateFromUI();
        return FReply::Handled();
    }
    FReply PrepareNewCopy()
    {
        if (Service->PrepareCopyFromUI() == 0) SyncDraftToView();
        return FReply::Handled();
    }
    FReply ImportJson()
    {
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        IDesktopPlatform* Desktop = FDesktopPlatformModule::TryGet();
        const TSharedPtr<IPlugin> Plugin = IPluginManager::Get().FindPlugin(TEXT("NodeForge"));
        if (!Desktop || !Plugin.IsValid())
        {
            State().ResultNotice = TEXT("未载入：文件选择接口或插件目录不可用；原输入和结果保留。");
            return FReply::Handled();
        }

        const FString WorkspaceRoot = Workspace();
        TArray<FString> SelectedFiles;
        const void* Parent = FSlateApplication::Get().FindBestParentWindowHandleForDialogs(DialogWindow.Pin());
        bool Selected=false;
        {
            Selected=Desktop->OpenFileDialog(Parent,TEXT("载入 NodeForge JSON（不会生成资产）"),
                FPaths::Combine(WorkspaceRoot,TEXT("Tests/Valid")),FString(),
                TEXT("JSON 文件 (*.json)|*.json"),EFileDialogFlags::None,SelectedFiles);
        }
        if(!Selected)
        {
            State().ResultNotice = TEXT("已取消载入；原输入、检查和结果保留。");
            return FReply::Handled();
        }
        if (SelectedFiles.Num() != 1 || !FPaths::GetExtension(SelectedFiles[0]).Equals(TEXT("json"), ESearchCase::IgnoreCase))
        {
            State().ResultNotice = TEXT("未载入：必须选择一个 JSON 文件；原输入和结果保留。");
            return FReply::Handled();
        }

        const FString Path=FPaths::ConvertRelativePathToFull(SelectedFiles[0]);
        if(FPaths::IsUnderDirectory(Path,WorkspaceRoot/TEXT("Reports/PluginControlSessions")))
        { State().ResultNotice=TEXT("会话私有文件不能作为构图输入。原稿保持。"); return FReply::Handled(); }
        FString Text,Hash,Error;
        if(!NodeForgePrototype::ReadInputFile(Path,Text,Hash,Error))
        {State().ResultNotice=TEXT("未载入，原输入和结果保留：")+Error;return FReply::Handled();}
        FString Normalized, Summary;
        const bool bChanged = NormalizeTextForUi(Text, Normalized, Summary);
        if(ReplaceInput(bChanged ? Normalized : Text,TEXT("file"),Path,Hash))
        {
            if(bChanged){NormalizationSummary=Summary;NormalizationSummaryText=Normalized;}
            State().ResultNotice=bChanged ? (TEXT("文件已载入输入区（") + Summary + TEXT("）")) : TEXT("文件已载入输入区，尚未生成；可检查或编辑，再点“生成”。");
        }
        return FReply::Handled();
    }

    FReply RelayoutSuccess()
    {
        if(Service->IsBusy())return FReply::Handled();
        FScopedSlowTask Progress(1.0f,FText::FromString(TEXT("正在校验节点、构图并编译…")));
        Service->RelayoutFromUI([&Progress](){Progress.MakeDialog(false);});
        return FReply::Handled();
    }
    UObject* ResultAsset() const
    {
        return State().LastAssetPath.IsEmpty() || ResultIsStale() ? nullptr : LoadObject<UObject>(nullptr,*(State().LastAssetPath+TEXT(".")+FPaths::GetCleanFilename(State().LastAssetPath)));
    }
    FReply LocateAsset()
    {
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        if (UObject* Asset=ResultAsset())
        { TArray<FAssetData> Assets; Assets.Add(FAssetData(Asset)); FModuleManager::LoadModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().SyncBrowserToAssets(Assets);State().ResultNotice=TEXT("已在内容浏览器定位本次生成资产。"); }
        else {State().LastAssetPath.Empty();State().ResultNotice=TEXT("目标资产当前不可定位，请查看结果报告。");}
        return FReply::Handled();
    }
    FReply OpenAsset()
    {
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        if (UObject* Asset=ResultAsset()) GEditor->GetEditorSubsystem<UAssetEditorSubsystem>()->OpenEditorForAsset(Asset);
        else {State().LastAssetPath.Empty();State().ResultNotice=TEXT("目标资产无法打开，请查看结果报告。");}
        return FReply::Handled();
    }

    FReply OpenReport()
    {
        if(Service->IsBusy())return FReply::Handled();FString Text,Error;
        if(NodeForgeResultView::Read(State().LastReportPath,Text,Error))ShowReportText(TEXT("报告"),Text,State().LastReportPath);
        else State().ResultNotice=Error;
        return FReply::Handled();
    }

    FReply CopyResultReport()
    {
        FNodeForgeEditorBusinessScope Guard(*Service); if (!Guard) return FReply::Handled();
        FString Json,Description;
        if(NodeForgeResultView::Read(State().LastReportPath,Json,Description))
        {
            FPlatformApplicationMisc::ClipboardCopy(*Json);
            TSharedPtr<FJsonObject> Report;
            if(FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json),Report) && Report)State().ResultText=NodeForgeResultView::Compact(Report.ToSharedRef());
            State().ResultNotice=TEXT("完整报告原文已复制，可与输入和节点规则一起交给 AI。请勿将报告作为构图输入。");
        }
        else
        {
            State().LastAssetPath.Empty();State().LastReadOnlyData.Empty();
            State().ResultText=TEXT("未复制结果报告：")+Description;State().ResultNotice.Empty();
            if(!HasReport())State().LastReportPath.Empty();
        }
        return FReply::Handled();
    }

    FSlateColorBrush Background{FLinearColor::FromSRGBColor(FColor(36,36,36))};
    FEditableTextBoxStyle InputStyle;
    FNodeForgePanelPreferences Preferences;
    FNodeForgeClientSelectionSync ClientSelectionSync;
    TSharedPtr<FNodeForgePanelPreferences> SettingsDraft;
    TSharedPtr<SBox> SettingsContent;
    FString SettingsError,ClientIconPath,SettingsPage,McpViewingClient,EditingClientId;
    TArray<uint8> ClientIconPng;
    TSharedPtr<SEditableTextBox> ClientNameBox,ClientDetailBox,SettingsDirectoryBox;
    TSharedPtr<SMultiLineEditableTextBox> ClientImportBox;
    bool bShowDirectoryPicker=true;
    bool PreferencesLoaded=false;
    FString PreferencesError;
    TSharedPtr<FSlateDynamicImageBrush> Brand;
    TSharedPtr<FSlateVectorImageBrush> Wordmark;
    TSharedPtr<SBox> CurrentIconBox;
    TSharedPtr<SScrollBar> InputScrollbar;
    TSharedPtr<SComboButton> AiButton;
    TSharedPtr<SBorder> ResizeHandle;
    TWeakPtr<SWindow> DialogWindow;
    float InputHeight=245.0f,ResizeInitial=245.0f,ResizeStart=0.0f;
    FButtonStyle BrowseButtonStyle;
    TSharedPtr<SMultiLineEditableTextBox> PasteBox;
    TSharedPtr<SEditableTextBox> RuleQueryBox;
    TSharedPtr<FNodeForgeEditorControlService> Service;
    bool bSyncingInput = false;
    uint64 DisplayedRevision = MAX_uint64;
    FString NormalizationSummary;
    FString NormalizationSummaryText;
};

TSharedRef<SWidget> NodeForgePanel::Create()
{
    return NodeForgeInstallationPanel::Create([]() -> TSharedRef<SWidget>
    { return SNew(SNodeForgePanel).SharedService(NodeForgePanel::GetProductService()); });
}
TSharedRef<SWidget> NodeForgePanel::CreateForReview(const FString& ReportPath)
{ return SNew(SNodeForgePanel).ReviewReportPath(ReportPath); }

