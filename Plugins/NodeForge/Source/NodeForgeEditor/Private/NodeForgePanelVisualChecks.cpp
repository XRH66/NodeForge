// Verify the production panel in a real SDockTab; review windows are diagnostics only.
#include "NodeForgePanel.h"
#include "NodeForgeEditorControlService.h"
#include "NodeForgePrototype.h"
#include "NodeForgeTestPaths.h"
#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Modules/ModuleManager.h"
#include "Framework/Application/SlateApplication.h"
#include "Framework/Docking/TabManager.h"
#include "Layout/ArrangedChildren.h"
#include "Widgets/SWindow.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SMultiLineEditableTextBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"
#include "ImageUtils.h"

namespace
{
struct FPanelCaseSpec
{
    int32 Width;
    int32 Height;
    bool bScrollEnd;
};

struct FMotionObservation
{
    int32 ObservableButtonCount = 0;
    int32 UnobservableButtonCount = 0;
    bool bMotionObservable = false;
    double MaxButtonRenderOffset = 0;
};

struct FPresentationMetrics
{
    bool StructureFound = false;
    bool MainTagsExact = false;
    bool CopyTagsExact = false;
    bool RuleTagsExact = false;
    bool ButtonGeometryValid = false;
    bool ButtonGroupsDoNotOverlap = false;
    bool NonButtonGroupsDoNotOverlap = false;
    bool CopyGroupOrdered = false;
    bool RuleGroupOrdered = false;
    bool MainGroupOrdered = false;
    int32 OverlapPairCount = 0;
    int32 NonButtonOverlapPairCount = 0;
    double MaxOverlap = 0;
    double MaxNonButtonOverlap = 0;
    double MaxOverlapWidth = 0;
    double MaxOverlapHeight = 0;
    double MaxMotionOffset = 0;
    TArray<FName> MainTags;
    TArray<FName> CopyTags;
    TArray<FName> RuleTags;
    TArray<TSharedPtr<SWidget>> MainButtons;
    TArray<TSharedPtr<SWidget>> CopyButtons;
    TArray<TSharedPtr<SWidget>> RuleButtons;
    TArray<TSharedPtr<FJsonValue>> Buttons;
    TArray<TSharedPtr<FJsonValue>> NonButtons;
    TArray<TSharedPtr<FJsonValue>> OverlapPairs;
    TArray<TSharedPtr<FJsonValue>> NonButtonOverlapPairs;

    bool PresentationPassed() const
    {
        return StructureFound && MainTagsExact && CopyTagsExact && RuleTagsExact
            && ButtonGeometryValid && ButtonGroupsDoNotOverlap && NonButtonGroupsDoNotOverlap
            && CopyGroupOrdered && RuleGroupOrdered && MainGroupOrdered;
    }

    void AddToJson(const TSharedRef<FJsonObject>& Item, const FString& Prefix) const
    {
        Item->SetBoolField(Prefix + TEXT("StructureFound"), StructureFound);
        Item->SetBoolField(Prefix + TEXT("MainTagsExact"), MainTagsExact);
        Item->SetBoolField(Prefix + TEXT("CopyTagsExact"), CopyTagsExact);
        Item->SetBoolField(Prefix + TEXT("RuleTagsExact"), RuleTagsExact);
        Item->SetBoolField(Prefix + TEXT("TagSetsExact"),
            MainTagsExact && CopyTagsExact && RuleTagsExact);
        Item->SetBoolField(Prefix + TEXT("ButtonGeometryValid"), ButtonGeometryValid);
        Item->SetBoolField(Prefix + TEXT("ButtonGroupsDoNotOverlap"), ButtonGroupsDoNotOverlap);
        Item->SetBoolField(Prefix + TEXT("NonButtonGroupsDoNotOverlap"), NonButtonGroupsDoNotOverlap);
        Item->SetBoolField(Prefix + TEXT("CopyGroupOrdered"), CopyGroupOrdered);
        Item->SetBoolField(Prefix + TEXT("RuleGroupOrdered"), RuleGroupOrdered);
        Item->SetBoolField(Prefix + TEXT("MainGroupOrdered"), MainGroupOrdered);
        Item->SetBoolField(Prefix + TEXT("PresentationPassed"), PresentationPassed());
        Item->SetNumberField(Prefix + TEXT("OverlapPairCount"), OverlapPairCount);
        Item->SetNumberField(Prefix + TEXT("MaxButtonOverlap"), MaxOverlap);
        Item->SetNumberField(Prefix + TEXT("MaxOverlapWidth"), MaxOverlapWidth);
        Item->SetNumberField(Prefix + TEXT("MaxOverlapHeight"), MaxOverlapHeight);
        Item->SetNumberField(Prefix + TEXT("NonButtonOverlapPairCount"), NonButtonOverlapPairCount);
        Item->SetNumberField(Prefix + TEXT("MaxNonButtonOverlap"), MaxNonButtonOverlap);
        Item->SetNumberField(Prefix + TEXT("MaxOverlap"),
            FMath::Max(MaxOverlap, MaxNonButtonOverlap));
        Item->SetArrayField(Prefix + TEXT("MainButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : MainTags) Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetArrayField(Prefix + TEXT("CopyButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : CopyTags) Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetArrayField(Prefix + TEXT("RuleButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : RuleTags) Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetArrayField(Prefix + TEXT("Buttons"), Buttons);
        Item->SetArrayField(Prefix + TEXT("NonButtons"), NonButtons);
        Item->SetArrayField(Prefix + TEXT("OverlapPairs"), OverlapPairs);
        Item->SetArrayField(Prefix + TEXT("NonButtonOverlapPairs"), NonButtonOverlapPairs);
    }
};

struct FSettleTrace
{
    int32 Frames = 0;
    int32 StableFrames = 0;
    bool bConverged = false;
    bool bMotionSettled = false;
    bool bSettled = false;
    bool bStoppedAtTimeLimit = false;
    bool bStoppedAtFrameLimit = false;
    double StartTimeSeconds = 0;
    double EndTimeSeconds = 0;
    double ElapsedSeconds = 0;
    double MaxObservedButtonRenderOffset = 0;
    double FinalScrollDesiredOffset = 0;
    double FinalScrollPhysicalOffset = 0;
    int32 ObservableMotionButtonCount = 0;
    int32 UnobservableMotionButtonCount = 0;
    bool bMotionObservable = false;
    TArray<TSharedPtr<FJsonValue>> FrameTrace;

    TSharedRef<FJsonObject> ToJson() const
    {
        const TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
        Result->SetNumberField(TEXT("frames"), Frames);
        Result->SetNumberField(TEXT("stableFrames"), StableFrames);
        Result->SetBoolField(TEXT("layoutConverged"), bConverged);
        Result->SetBoolField(TEXT("motionSettled"), bMotionSettled);
        Result->SetBoolField(TEXT("settled"), bSettled);
        Result->SetBoolField(TEXT("stoppedAtTimeLimit"), bStoppedAtTimeLimit);
        Result->SetBoolField(TEXT("stoppedAtFrameLimit"), bStoppedAtFrameLimit);
        Result->SetNumberField(TEXT("startTimeSeconds"), StartTimeSeconds);
        Result->SetNumberField(TEXT("endTimeSeconds"), EndTimeSeconds);
        Result->SetNumberField(TEXT("elapsedSeconds"), ElapsedSeconds);
        Result->SetNumberField(TEXT("maxObservedButtonRenderOffset"), MaxObservedButtonRenderOffset);
        Result->SetNumberField(TEXT("finalScrollDesiredOffset"), FinalScrollDesiredOffset);
        Result->SetNumberField(TEXT("finalScrollPhysicalOffset"), FinalScrollPhysicalOffset);
        Result->SetNumberField(TEXT("observableMotionButtonCount"), ObservableMotionButtonCount);
        Result->SetNumberField(TEXT("unobservableMotionButtonCount"), UnobservableMotionButtonCount);
        Result->SetBoolField(TEXT("motionObservable"), bMotionObservable);
        Result->SetArrayField(TEXT("frames"), FrameTrace);
        return Result;
    }
};

bool HasExactTags(TArray<FName> Actual, const TArray<FName>& Expected)
{
    if (Actual.Num() != Expected.Num()) return false;
    for (const FName& Tag : Expected)
    {
        int32 Index = INDEX_NONE;
        if (!Actual.Find(Tag, Index)) return false;
        Actual.RemoveAt(Index);
    }
    return Actual.IsEmpty();
}

FSlateRect UnionRects(const TArray<FSlateRect>& Rects, bool& bValid)
{
    bValid = Rects.Num() > 0;
    if (!bValid) return FSlateRect(0, 0, 0, 0);
    FSlateRect Result = Rects[0];
    for (int32 Index = 1; Index < Rects.Num(); ++Index)
    {
        Result.Left = FMath::Min(Result.Left, Rects[Index].Left);
        Result.Top = FMath::Min(Result.Top, Rects[Index].Top);
        Result.Right = FMath::Max(Result.Right, Rects[Index].Right);
        Result.Bottom = FMath::Max(Result.Bottom, Rects[Index].Bottom);
    }
    return Result;
}

void SetRectFields(const TSharedRef<FJsonObject>& Object, const FString& Prefix, const FSlateRect& Rect)
{
    Object->SetNumberField(Prefix + TEXT("Left"), Rect.Left);
    Object->SetNumberField(Prefix + TEXT("Top"), Rect.Top);
    Object->SetNumberField(Prefix + TEXT("Right"), Rect.Right);
    Object->SetNumberField(Prefix + TEXT("Bottom"), Rect.Bottom);
}

void SetRectDeltaFields(const TSharedRef<FJsonObject>& Object, const FString& Prefix,
    const FSlateRect& LayoutRect, const FSlateRect& CachedRect)
{
    Object->SetNumberField(Prefix + TEXT("Left"), LayoutRect.Left - CachedRect.Left);
    Object->SetNumberField(Prefix + TEXT("Top"), LayoutRect.Top - CachedRect.Top);
    Object->SetNumberField(Prefix + TEXT("Right"), LayoutRect.Right - CachedRect.Right);
    Object->SetNumberField(Prefix + TEXT("Bottom"), LayoutRect.Bottom - CachedRect.Bottom);
}

class FPanelProbe
{
public:
    explicit FPanelProbe(const TSharedRef<SWidget>& InRoot) : Root(InRoot) {}

    bool Discover()
    {
        Input.Reset();
        Summary.Reset();
        Generate.Reset();
        RuleSection.Reset();
        RuleQuery.Reset();
        CopyTitle.Reset();
        CopySection.Reset();
        PanelScroll.Reset();
        ScrollPanel.Reset();
        RulesMaterial.Reset();
        MainActions.Reset();
        RuleActions.Reset();
        Paths.Reset();
        TagCounts.Reset();
        CopyTitleCount = 0;
        RuleQueryCount = 0;

        TFunction<void(const TSharedRef<SWidget>&, TArray<TSharedRef<SWidget>>, int32)> Visit;
        Visit = [&](const TSharedRef<SWidget>& Widget, TArray<TSharedRef<SWidget>> Ancestors, int32 Depth)
        {
            if (Depth > 96) return;
            Ancestors.Add(Widget);
            const FName Tag = Widget->GetTag();
            if (Tag == TEXT("NodeForge.Input")) Input = Widget;
            if (Tag == TEXT("NodeForge.InputSource")) Summary = Widget;
            if (Tag == TEXT("NodeForge.Generate")) Generate = Widget;
            if (Tag == TEXT("NodeForge.RuleSection")) RuleSection = Widget;
            if (Tag == TEXT("NodeForge.CopySection")) CopySection = Widget;
            if (Tag == TEXT("NodeForge.PanelScroll")) PanelScroll = Widget;
            if (Tag == TEXT("NodeForge.RulesMaterial")) RulesMaterial = Widget;
            if (Widget->GetType() == TEXT("STextBlock")
                && StaticCastSharedRef<STextBlock>(Widget)->GetText().ToString() == TEXT("构图与副本"))
            {
                CopyTitle = Widget;
                ++CopyTitleCount;
            }
            if (Widget->GetType() == TEXT("SEditableTextBox")
                && StaticCastSharedRef<SEditableTextBox>(Widget)->GetHintText().ToString()
                    == TEXT("节点或函数名称；留空查询该类全部规则"))
            {
                RuleQuery = Widget;
                ++RuleQueryCount;
            }
            TagCounts.FindOrAdd(Tag) += 1;
            Paths.Add(&Widget.Get(), Ancestors);
            FChildren* Children = Widget->GetChildren();
            for (int32 Index = 0; Children && Index < Children->Num(); ++Index)
            {
                Visit(Children->GetChildAt(Index), Ancestors, Depth + 1);
            }
        };
        Visit(Root, TArray<TSharedRef<SWidget>>(), 0);

        int32 ScrollPanelCount = 0;
        for (const auto& Entry : Paths)
        {
            const TArray<TSharedRef<SWidget>>& Path = Entry.Value;
            const TSharedRef<SWidget>& Widget = Path.Last();
            if (PanelScroll && Widget->GetType() == TEXT("SScrollPanel")
                && Path.ContainsByPredicate([&](const TSharedRef<SWidget>& Ancestor)
                {
                    return &Ancestor.Get() == PanelScroll.Get();
                }))
            {
                ScrollPanel = Widget;
                ++ScrollPanelCount;
            }
        }
        MainActions = ClosestAncestorOfType(Generate, TEXT("SWrapBox"));
        RuleActions = ClosestAncestorOfType(RulesMaterial, TEXT("SWrapBox"));
        RefreshLayoutGeometries();

        return TagCount(TEXT("NodeForge.Input")) == 1
            && TagCount(TEXT("NodeForge.InputSource")) == 1
            && TagCount(TEXT("NodeForge.Generate")) == 1
            && TagCount(TEXT("NodeForge.RuleSection")) == 1
            && TagCount(TEXT("NodeForge.CopySection")) == 1
            && TagCount(TEXT("NodeForge.PanelScroll")) == 1
            && TagCount(TEXT("NodeForge.RulesMaterial")) == 1
            && Input && Input->GetType() == TEXT("SMultiLineEditableTextBox")
            && Summary && Summary->GetType() == TEXT("STextBlock")
            && Generate && Generate->GetType() == TEXT("SButton")
            && RuleSection && RuleSection->GetType() == TEXT("STextBlock")
            && StaticCastSharedPtr<STextBlock>(RuleSection)->GetText().ToString() == TEXT("规则与资源")
            && RuleQuery && RuleQuery->GetType() == TEXT("SEditableTextBox") && RuleQueryCount == 1
            && CopyTitle && CopyTitle->GetType() == TEXT("STextBlock") && CopyTitleCount == 1
            && CopySection && CopySection->GetType() == TEXT("SWrapBox")
            && PanelScroll && PanelScroll->GetType() == TEXT("SScrollBox")
            && RulesMaterial && RulesMaterial->GetType() == TEXT("SButton")
            && MainActions && RuleActions && ScrollPanel && ScrollPanelCount == 1
            && bLayoutGeometryValid;
    }

    const TSharedRef<SWidget>& GetRoot() const { return Root; }
    TSharedPtr<SWidget> GetInput() const { return Input; }
    TSharedPtr<SWidget> GetSummary() const { return Summary; }
    TSharedPtr<SWidget> GetGenerate() const { return Generate; }
    TSharedPtr<SWidget> GetRuleSection() const { return RuleSection; }
    TSharedPtr<SWidget> GetRuleQuery() const { return RuleQuery; }
    TSharedPtr<SWidget> GetCopyTitle() const { return CopyTitle; }
    TSharedPtr<SWidget> GetCopySection() const { return CopySection; }
    TSharedPtr<SWidget> GetPanelScroll() const { return PanelScroll; }
    TSharedPtr<SWidget> GetScrollPanel() const { return ScrollPanel; }
    TSharedPtr<SWidget> GetMainActions() const { return MainActions; }
    TSharedPtr<SWidget> GetRuleActions() const { return RuleActions; }

    TArray<TSharedPtr<SWidget>> GetGroupButtons(const TSharedPtr<SWidget>& Group) const
    {
        TArray<TSharedPtr<SWidget>> Buttons;
        if (!Group) return Buttons;
        for (const auto& Entry : Paths)
        {
            const TArray<TSharedRef<SWidget>>& Path = Entry.Value;
            const TSharedRef<SWidget>& Widget = Path.Last();
            if (Widget->GetType() == TEXT("SButton")
                && Path.ContainsByPredicate([&](const TSharedRef<SWidget>& Ancestor)
                {
                    return &Ancestor.Get() == Group.Get();
                }))
            {
                Buttons.Add(Widget);
            }
        }
        return Buttons;
    }

    TArray<FName> GetGroupTags(const TArray<TSharedPtr<SWidget>>& Buttons) const
    {
        TArray<FName> Tags;
        for (const TSharedPtr<SWidget>& Button : Buttons) Tags.Add(Button->GetTag());
        return Tags;
    }

    FSlateRect CachedRectInPanel(const TSharedRef<SWidget>& Widget) const
    {
        const FGeometry& Geometry = Widget->GetCachedGeometry();
        const FGeometry& PanelGeometry = Root->GetCachedGeometry();
        const FVector2D Start = PanelGeometry.AbsoluteToLocal(Geometry.GetAbsolutePosition());
        const FVector2D End = PanelGeometry.AbsoluteToLocal(Geometry.LocalToAbsolute(Geometry.GetLocalSize()));
        return FSlateRect(Start.X, Start.Y, End.X, End.Y);
    }

    FSlateRect RectInPanel(const TSharedRef<SWidget>& Widget) const
    {
        return CachedRectInPanel(Widget);
    }

    FSlateRect LayoutRectInPanel(const TSharedRef<SWidget>& Widget) const
    {
        const FGeometry* Geometry = LayoutGeometries.Find(&Widget.Get());
        const FGeometry* PanelGeometry = LayoutGeometries.Find(&Root.Get());
        if (!Geometry || !PanelGeometry) return FSlateRect(0, 0, 0, 0);
        const FVector2D LayoutStart = FVector2D(Geometry->GetAccumulatedLayoutTransform().GetTranslation());
        const FVector2D LayoutSize = FVector2D(Geometry->GetLocalSize())
            * Geometry->GetAccumulatedLayoutTransform().GetScale();
        const FVector2D Start = PanelGeometry->AbsoluteToLocal(LayoutStart);
        const FVector2D End = PanelGeometry->AbsoluteToLocal(LayoutStart + LayoutSize);
        return FSlateRect(Start.X, Start.Y, End.X, End.Y);
    }

    FVector2D LayoutLocalSize(const TSharedPtr<SWidget>& Widget) const
    {
        const FGeometry* Geometry = Widget ? LayoutGeometries.Find(Widget.Get()) : nullptr;
        return Geometry ? FVector2D(Geometry->GetLocalSize()) : FVector2D::ZeroVector;
    }

    FVector2D RenderOffset(const TSharedRef<SWidget>& Widget) const
    {
        const FGeometry& Geometry = Widget->GetCachedGeometry();
        return FVector2D(Geometry.GetAbsolutePosition())
            - FVector2D(Geometry.GetAccumulatedLayoutTransform().GetTranslation());
    }

    bool VisibleInPanel(const TSharedPtr<SWidget>& Widget) const
    {
        if (!Widget || !Widget->GetVisibility().IsVisible()) return false;
        const FVector2D Local = LayoutLocalSize(Widget);
        const FSlateRect LayoutRect = LayoutRectInPanel(Widget.ToSharedRef());
        const FVector2D RootSize = LayoutLocalSize(Root);
        if (Local.X <= 0 || Local.Y <= 0 || RootSize.X <= 0 || RootSize.Y <= 0) return false;
        if (!Contains(FSlateRect(0, 0, RootSize.X, RootSize.Y), LayoutRect))
            return false;
        const TArray<TSharedRef<SWidget>>* Ancestors = Paths.Find(Widget.Get());
        if (!Ancestors) return false;
        for (const TSharedRef<SWidget>& Parent : *Ancestors)
        {
            if (!Parent->GetVisibility().IsVisible()) return false;
            const EWidgetClipping Clipping = Parent->GetClipping();
            if (Clipping != EWidgetClipping::Inherit
                && !Contains(LayoutRectInPanel(Parent), LayoutRect))
                return false;
        }
        return true;
    }

    bool IsPaintObservable(const TSharedPtr<SWidget>& Widget) const
    {
        if (!Widget || !Widget->GetVisibility().IsVisible()) return false;
        const FVector2D Local = LayoutLocalSize(Widget);
        if (Local.X <= 0 || Local.Y <= 0) return false;
        const FSlateRect WidgetRect = LayoutRectInPanel(Widget.ToSharedRef());
        const FVector2D RootSize = LayoutLocalSize(Root);
        if (!IntersectsWidgetRect(FSlateRect(0, 0, RootSize.X, RootSize.Y), WidgetRect)) return false;
        const TArray<TSharedRef<SWidget>>* Ancestors = Paths.Find(Widget.Get());
        if (!Ancestors) return false;
        for (const TSharedRef<SWidget>& Parent : *Ancestors)
        {
            if (!Parent->GetVisibility().IsVisible()) return false;
            if (Parent->GetClipping() != EWidgetClipping::Inherit
                && !IntersectsWidgetRect(LayoutRectInPanel(Parent), WidgetRect))
                return false;
        }
        return !PanelScroll
            || IntersectsWidgetRect(LayoutRectInPanel(PanelScroll.ToSharedRef()), WidgetRect);
    }

    bool ButtonsFullyVisible(const TArray<TSharedPtr<SWidget>>& Buttons,
        const TSharedPtr<SWidget>& Viewport) const
    {
        if (Buttons.IsEmpty()) return false;
        const bool bCheckViewport = Viewport.IsValid();
        const FSlateRect ViewRect = bCheckViewport
            ? LayoutRectInPanel(Viewport.ToSharedRef()) : FSlateRect(0, 0, 0, 0);
        for (const TSharedPtr<SWidget>& Button : Buttons)
        {
            if (!VisibleInPanel(Button)) return false;
            if (bCheckViewport && !Contains(ViewRect, LayoutRectInPanel(Button.ToSharedRef()))) return false;
        }
        return true;
    }

    TArray<double> GeometrySignature()
    {
        TArray<double> Values;
        auto AddRect = [&](const FSlateRect& Rect)
        {
            Values.Add(Rect.Left);
            Values.Add(Rect.Top);
            Values.Add(Rect.Right);
            Values.Add(Rect.Bottom);
        };
        auto AddWidget = [&](const TSharedPtr<SWidget>& Widget)
        {
            if (!Widget) return;
            const FVector2D Local = LayoutLocalSize(Widget);
            Values.Add(Local.X);
            Values.Add(Local.Y);
            AddRect(LayoutRectInPanel(Widget.ToSharedRef()));
        };

        AddWidget(Input);
        AddWidget(Summary);
        AddWidget(Generate);
        AddWidget(MainActions);
        AddWidget(CopyTitle);
        AddWidget(CopySection);
        AddWidget(RuleSection);
        AddWidget(RuleQuery);
        AddWidget(RuleActions);
        AddWidget(PanelScroll);
        AddWidget(ScrollPanel);
        for (const TSharedPtr<SWidget>& Button : GetGroupButtons(MainActions)) AddWidget(Button);
        for (const TSharedPtr<SWidget>& Button : GetGroupButtons(CopySection)) AddWidget(Button);
        for (const TSharedPtr<SWidget>& Button : GetGroupButtons(RuleActions)) AddWidget(Button);
        if (PanelScroll && PanelScroll->GetType() == TEXT("SScrollBox"))
        {
            const auto Scroll = StaticCastSharedPtr<SScrollBox>(PanelScroll);
            Values.Add(Scroll->GetScrollOffset());
            Values.Add(Scroll->GetScrollOffsetOfEnd());
            Values.Add(Scroll->GetViewFraction());
            Values.Add(Scroll->GetViewOffsetFraction());
        }
        if (ScrollPanel && ScrollPanel->GetType() == TEXT("SScrollPanel"))
        {
            Values.Add(StaticCastSharedPtr<SScrollPanel>(ScrollPanel)->PhysicalOffset);
        }
        return Values;
    }

    static bool SameGeometry(const TArray<double>& A, const TArray<double>& B, double Tolerance)
    {
        if (A.Num() != B.Num()) return false;
        for (int32 Index = 0; Index < A.Num(); ++Index)
        {
            if (!FMath::IsFinite(A[Index]) || !FMath::IsFinite(B[Index])
                || FMath::Abs(A[Index] - B[Index]) > Tolerance)
            {
                return false;
            }
        }
        return true;
    }

    FMotionObservation ObserveButtonMotion() const
    {
        FMotionObservation Result;
        TArray<TSharedPtr<SWidget>> All = GetGroupButtons(MainActions);
        All.Append(GetGroupButtons(CopySection));
        All.Append(GetGroupButtons(RuleActions));
        for (const TSharedPtr<SWidget>& Button : All)
        {
            if (!IsPaintObservable(Button))
            {
                ++Result.UnobservableButtonCount;
                continue;
            }
            ++Result.ObservableButtonCount;
            const FVector2D Offset = RenderOffset(Button.ToSharedRef());
            Result.MaxButtonRenderOffset = FMath::Max(Result.MaxButtonRenderOffset,
                FMath::Max(FMath::Abs(Offset.X), FMath::Abs(Offset.Y)));
        }
        Result.bMotionObservable = Result.ObservableButtonCount > 0;
        return Result;
    }

    TSharedRef<FJsonObject> MotionDiagnostic() const
    {
        const auto Result = MakeShared<FJsonObject>();
        const FMotionObservation Observation = ObserveButtonMotion();
        Result->SetNumberField(TEXT("maxButtonRenderOffset"), Observation.MaxButtonRenderOffset);
        Result->SetNumberField(TEXT("observableButtonCount"), Observation.ObservableButtonCount);
        Result->SetNumberField(TEXT("unobservableButtonCount"), Observation.UnobservableButtonCount);
        Result->SetBoolField(TEXT("motionObservable"), Observation.bMotionObservable);
        Result->SetStringField(TEXT("source"),
            TEXT("Only buttons intersecting the current layout viewport are observable. Render offset is cached paint geometry absolute position minus cached accumulated layout translation; off-viewport offsets are diagnostics and never count toward settling."));

        TArray<TSharedPtr<FJsonValue>> Buttons;
        TArray<TSharedPtr<FJsonValue>> UnobservableButtons;
        TSet<const SWidget*> MotionWidgets;
        TArray<TSharedPtr<FJsonValue>> MotionWidgetValues;
        double MaxAncestorOffset = 0;
        TArray<TSharedPtr<SWidget>> All = GetGroupButtons(MainActions);
        All.Append(GetGroupButtons(CopySection));
        All.Append(GetGroupButtons(RuleActions));
        for (const TSharedPtr<SWidget>& Button : All)
        {
            const bool bObservable = IsPaintObservable(Button);
            const FVector2D Offset = RenderOffset(Button.ToSharedRef());
            const auto ButtonValue = MakeShared<FJsonObject>();
            ButtonValue->SetStringField(TEXT("tag"), Button->GetTag().ToString());
            ButtonValue->SetBoolField(TEXT("observable"), bObservable);
            SetRectFields(ButtonValue, TEXT("layout"), LayoutRectInPanel(Button.ToSharedRef()));
            SetRectFields(ButtonValue, TEXT("cached"), CachedRectInPanel(Button.ToSharedRef()));
            if (bObservable)
            {
                ButtonValue->SetNumberField(TEXT("renderOffsetX"), Offset.X);
                ButtonValue->SetNumberField(TEXT("renderOffsetY"), Offset.Y);
            }
            else
            {
                ButtonValue->SetStringField(TEXT("reason"), TEXT("outsidePaintViewport"));
                ButtonValue->SetNumberField(TEXT("cachedRenderOffsetX"), Offset.X);
                ButtonValue->SetNumberField(TEXT("cachedRenderOffsetY"), Offset.Y);
                UnobservableButtons.Add(MakeShared<FJsonValueObject>(ButtonValue));
            }
            Buttons.Add(MakeShared<FJsonValueObject>(ButtonValue));

            const TArray<TSharedRef<SWidget>>* Path = Paths.Find(Button.Get());
            if (!Path) continue;
            for (const TSharedRef<SWidget>& Ancestor : *Path)
            {
                const TOptional<FSlateRenderTransform>& Transform = Ancestor->GetRenderTransform();
                if (!bObservable || !Transform.IsSet()) continue;
                if (!MotionWidgets.Contains(&Ancestor.Get()))
                {
                    MotionWidgets.Add(&Ancestor.Get());
                    const FVector2D Translation = FVector2D(Transform.GetValue().GetTranslation());
                    MaxAncestorOffset = FMath::Max(MaxAncestorOffset,
                        FMath::Max(FMath::Abs(Translation.X), FMath::Abs(Translation.Y)));
                    const auto MotionValue = MakeShared<FJsonObject>();
                    MotionValue->SetStringField(TEXT("type"), Ancestor->GetType().ToString());
                    MotionValue->SetNumberField(TEXT("x"), Translation.X);
                    MotionValue->SetNumberField(TEXT("y"), Translation.Y);
                    MotionWidgetValues.Add(MakeShared<FJsonValueObject>(MotionValue));
                }
            }
        }
        Result->SetArrayField(TEXT("buttons"), Buttons);
        Result->SetArrayField(TEXT("unobservableButtons"), UnobservableButtons);
        Result->SetArrayField(TEXT("nonZeroMotionAncestors"), MotionWidgetValues);
        Result->SetNumberField(TEXT("motionAncestorCount"), MotionWidgets.Num());
        Result->SetNumberField(TEXT("maxAncestorRenderOffset"), MaxAncestorOffset);
        Result->SetBoolField(TEXT("motionSettled"),
            Observation.bMotionObservable && Observation.MaxButtonRenderOffset <= 0.5
            && MaxAncestorOffset <= 0.5);
        return Result;
    }

    TSharedRef<FJsonObject> WrapDiagnostic(const TSharedPtr<SWidget>& Wrap,
        const TArray<TSharedPtr<SWidget>>& Buttons, const TCHAR* Name) const
    {
        const auto Result = MakeShared<FJsonObject>();
        Result->SetStringField(TEXT("name"), Name);
        Result->SetBoolField(TEXT("found"), Wrap.IsValid());
        if (!Wrap) return Result;

        const FVector2D Cached = Wrap->GetCachedGeometry().GetLocalSize();
        const FVector2D Layout = LayoutLocalSize(Wrap);
        const FVector2D Desired = Wrap->GetDesiredSize();
        Result->SetNumberField(TEXT("cachedWidth"), Cached.X);
        Result->SetNumberField(TEXT("cachedHeight"), Cached.Y);
        Result->SetNumberField(TEXT("layoutWidth"), Layout.X);
        Result->SetNumberField(TEXT("layoutHeight"), Layout.Y);
        Result->SetNumberField(TEXT("desiredWidth"), Desired.X);
        Result->SetNumberField(TEXT("desiredHeight"), Desired.Y);
        Result->SetNumberField(TEXT("cachedMinusDesiredHeight"), Cached.Y - Desired.Y);
        Result->SetNumberField(TEXT("childCount"), Buttons.Num());

        TArray<FSlateRect> RenderRects;
        TArray<FSlateRect> LayoutRects;
        TArray<TSharedPtr<FJsonValue>> Tags;
        for (const TSharedPtr<SWidget>& Button : Buttons)
        {
            RenderRects.Add(RectInPanel(Button.ToSharedRef()));
            LayoutRects.Add(LayoutRectInPanel(Button.ToSharedRef()));
            Tags.Add(MakeShared<FJsonValueString>(Button->GetTag().ToString()));
        }
        bool bRenderValid = false;
        bool bLayoutValid = false;
        const FSlateRect RenderUnion = UnionRects(RenderRects, bRenderValid);
        const FSlateRect LayoutUnion = UnionRects(LayoutRects, bLayoutValid);
        const FSlateRect CachedContainer = CachedRectInPanel(Wrap.ToSharedRef());
        const FSlateRect LayoutContainer = LayoutRectInPanel(Wrap.ToSharedRef());
        bool bCachedOutside = false;
        for (const FSlateRect& Child : RenderRects)
        {
            if (!Contains(CachedContainer, Child))
            {
                bCachedOutside = true;
                break;
            }
        }
        bool bLayoutOutside = false;
        for (const FSlateRect& Child : LayoutRects)
        {
            if (!Contains(LayoutContainer, Child))
            {
                bLayoutOutside = true;
                break;
            }
        }
        Result->SetBoolField(TEXT("childUnionValid"), bRenderValid);
        Result->SetBoolField(TEXT("layoutChildUnionValid"), bLayoutValid);
        Result->SetBoolField(TEXT("cachedChildrenOutsideContainer"), bCachedOutside);
        Result->SetBoolField(TEXT("childrenOutsideContainer"), bLayoutOutside);
        Result->SetNumberField(TEXT("renderUnionHeight"), RenderUnion.Bottom - RenderUnion.Top);
        Result->SetNumberField(TEXT("layoutUnionHeight"), LayoutUnion.Bottom - LayoutUnion.Top);
        Result->SetNumberField(TEXT("cachedContainerHeight"), CachedContainer.Bottom - CachedContainer.Top);
        Result->SetNumberField(TEXT("containerHeight"), LayoutContainer.Bottom - LayoutContainer.Top);
        SetRectFields(Result, TEXT("cachedContainer"), CachedContainer);
        SetRectFields(Result, TEXT("layoutContainer"), LayoutContainer);
        SetRectDeltaFields(Result, TEXT("layoutMinusCachedContainer"),
            LayoutContainer, CachedContainer);
        TArray<TSharedPtr<FJsonValue>> RenderUnionValues;
        RenderUnionValues.Add(MakeShared<FJsonValueNumber>(RenderUnion.Left));
        RenderUnionValues.Add(MakeShared<FJsonValueNumber>(RenderUnion.Top));
        RenderUnionValues.Add(MakeShared<FJsonValueNumber>(RenderUnion.Right));
        RenderUnionValues.Add(MakeShared<FJsonValueNumber>(RenderUnion.Bottom));
        Result->SetArrayField(TEXT("childRenderUnion"), RenderUnionValues);
        TArray<TSharedPtr<FJsonValue>> LayoutUnionValues;
        LayoutUnionValues.Add(MakeShared<FJsonValueNumber>(LayoutUnion.Left));
        LayoutUnionValues.Add(MakeShared<FJsonValueNumber>(LayoutUnion.Top));
        LayoutUnionValues.Add(MakeShared<FJsonValueNumber>(LayoutUnion.Right));
        LayoutUnionValues.Add(MakeShared<FJsonValueNumber>(LayoutUnion.Bottom));
        Result->SetArrayField(TEXT("childLayoutUnion"), LayoutUnionValues);
        Result->SetArrayField(TEXT("childTags"), Tags);
        return Result;
    }

    TSharedRef<FJsonObject> ContainerDiagnostic(const TSharedPtr<SWidget>& Widget,
        const TCHAR* Name) const
    {
        const TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
        Result->SetStringField(TEXT("name"), Name);
        Result->SetBoolField(TEXT("found"), Widget.IsValid());
        if (!Widget) return Result;
        const FSlateRect CachedRect = CachedRectInPanel(Widget.ToSharedRef());
        const FSlateRect LayoutRect = LayoutRectInPanel(Widget.ToSharedRef());
        const FVector2D CachedSize = Widget->GetCachedGeometry().GetLocalSize();
        const FVector2D LayoutSize = LayoutLocalSize(Widget);
        Result->SetNumberField(TEXT("cachedWidth"), CachedSize.X);
        Result->SetNumberField(TEXT("cachedHeight"), CachedSize.Y);
        Result->SetNumberField(TEXT("layoutWidth"), LayoutSize.X);
        Result->SetNumberField(TEXT("layoutHeight"), LayoutSize.Y);
        SetRectFields(Result, TEXT("cachedRect"), CachedRect);
        SetRectFields(Result, TEXT("layoutRect"), LayoutRect);
        SetRectDeltaFields(Result, TEXT("layoutMinusCachedRect"), LayoutRect, CachedRect);
        return Result;
    }

    FSettleTrace Stabilize(const TSharedRef<SWindow>& Window, bool bAdvanceAnimation,
        int32 MaxFrames, double MaxSeconds, bool bRequireMotion)
    {
        FSettleTrace Result;
        Result.StartTimeSeconds = FSlateApplication::Get().GetCurrentTime();
        TArray<double> Previous;
        for (int32 Frame = 1; Frame <= MaxFrames; ++Frame)
        {
            if (bAdvanceAnimation)
            {
                // ForceRedrawWindow does not advance FSlateApplication's animation clock.
                FPlatformProcess::Sleep(0.02f);
                FSlateApplication::Get().Tick(ESlateTickType::Time);
            }
            const double CurrentTime = FSlateApplication::Get().GetCurrentTime();
            const float DeltaTime = FSlateApplication::Get().GetDeltaTime();
            FSlateApplication::Get().ForceRedrawWindow(Window);
            const double CurrentTimeAfterRedraw = FSlateApplication::Get().GetCurrentTime();
            const double RedrawSeconds = FMath::Max(0.0, CurrentTimeAfterRedraw - CurrentTime);
            const bool bDiscovered = Discover();
            double DesiredOffset = 0;
            double PhysicalOffset = 0;
            double MotionOffset = 0;
            int32 ObservableMotionButtonCount = 0;
            int32 UnobservableMotionButtonCount = 0;
            bool bMotionObservable = false;
            TArray<double> Current;
            if (bDiscovered)
            {
                if (PanelScroll && PanelScroll->GetType() == TEXT("SScrollBox"))
                {
                    DesiredOffset = StaticCastSharedPtr<SScrollBox>(PanelScroll)->GetScrollOffset();
                }
                if (ScrollPanel && ScrollPanel->GetType() == TEXT("SScrollPanel"))
                {
                    PhysicalOffset = StaticCastSharedPtr<SScrollPanel>(ScrollPanel)->PhysicalOffset;
                }
                const FMotionObservation Motion = ObserveButtonMotion();
                ObservableMotionButtonCount = Motion.ObservableButtonCount;
                UnobservableMotionButtonCount = Motion.UnobservableButtonCount;
                bMotionObservable = Motion.bMotionObservable;
                MotionOffset = Motion.MaxButtonRenderOffset;
                Current = GeometrySignature();
            }

            if (bDiscovered && Frame > 1 && SameGeometry(Previous, Current, LayoutTolerance))
            {
                ++Result.StableFrames;
            }
            else
            {
                Result.StableFrames = bDiscovered ? 1 : 0;
            }

            Result.Frames = Frame;
            Result.bConverged = Result.StableFrames >= 2;
            Result.ObservableMotionButtonCount = ObservableMotionButtonCount;
            Result.UnobservableMotionButtonCount = UnobservableMotionButtonCount;
            Result.bMotionObservable = bMotionObservable;
            Result.bMotionSettled = bDiscovered && bMotionObservable && MotionOffset <= 0.5;
            Result.MaxObservedButtonRenderOffset = FMath::Max(
                Result.MaxObservedButtonRenderOffset, MotionOffset);
            Result.FinalScrollDesiredOffset = DesiredOffset;
            Result.FinalScrollPhysicalOffset = PhysicalOffset;
            Result.EndTimeSeconds = CurrentTimeAfterRedraw;
            Result.ElapsedSeconds = FMath::Max(0.0, CurrentTimeAfterRedraw - Result.StartTimeSeconds);

            const TSharedRef<FJsonObject> FrameJson = MakeShared<FJsonObject>();
            FrameJson->SetNumberField(TEXT("frame"), Frame);
            FrameJson->SetNumberField(TEXT("slateCurrentTimeSeconds"), CurrentTime);
            FrameJson->SetNumberField(TEXT("slateCurrentTimeAfterRedrawSeconds"), CurrentTimeAfterRedraw);
            FrameJson->SetNumberField(TEXT("redrawWallSeconds"), RedrawSeconds);
            FrameJson->SetNumberField(TEXT("slateDeltaTimeSeconds"), DeltaTime);
            FrameJson->SetNumberField(TEXT("elapsedSeconds"), Result.ElapsedSeconds);
            FrameJson->SetNumberField(TEXT("scrollDesiredOffset"), DesiredOffset);
            FrameJson->SetNumberField(TEXT("scrollPhysicalOffset"), PhysicalOffset);
            FrameJson->SetNumberField(TEXT("maxButtonRenderOffset"), MotionOffset);
            FrameJson->SetNumberField(TEXT("observableMotionButtonCount"), ObservableMotionButtonCount);
            FrameJson->SetNumberField(TEXT("unobservableMotionButtonCount"), UnobservableMotionButtonCount);
            FrameJson->SetBoolField(TEXT("motionObservable"), bMotionObservable);
            FrameJson->SetNumberField(TEXT("stableFrames"), Result.StableFrames);
            FrameJson->SetBoolField(TEXT("discovered"), bDiscovered);
            FrameJson->SetBoolField(TEXT("layoutConverged"), Result.bConverged);
            FrameJson->SetBoolField(TEXT("motionSettled"), Result.bMotionSettled);
            Result.FrameTrace.Add(MakeShared<FJsonValueObject>(FrameJson));

            if (Result.bConverged && (!bRequireMotion || Result.bMotionSettled))
            {
                Result.bSettled = Result.bConverged && Result.bMotionSettled;
                break;
            }
            if (bAdvanceAnimation && MaxSeconds > 0 && Result.ElapsedSeconds >= MaxSeconds)
            {
                Result.bStoppedAtTimeLimit = true;
                break;
            }
            if (Frame >= MaxFrames)
            {
                Result.bStoppedAtFrameLimit = true;
                break;
            }
            Previous = MoveTemp(Current);
        }
        Result.EndTimeSeconds = FSlateApplication::Get().GetCurrentTime();
        Result.ElapsedSeconds = FMath::Max(0.0, Result.EndTimeSeconds - Result.StartTimeSeconds);
        return Result;
    }

    static constexpr double LayoutTolerance = 0.01;

private:
    static bool IntersectsWidgetRect(const FSlateRect& A, const FSlateRect& B)
    {
        return FMath::Min(A.Right, B.Right) - FMath::Max(A.Left, B.Left) > 0.5
            && FMath::Min(A.Bottom, B.Bottom) - FMath::Max(A.Top, B.Top) > 0.5;
    }

    static bool Contains(const FSlateRect& Outer, const FSlateRect& Inner)
    {
        return Inner.Left >= Outer.Left - 1.0
            && Inner.Top >= Outer.Top - 1.0
            && Inner.Right <= Outer.Right + 1.0
            && Inner.Bottom <= Outer.Bottom + 1.0;
    }

    void RefreshLayoutGeometries()
    {
        LayoutGeometries.Reset();
        bLayoutGeometryValid = false;
        const FGeometry RootGeometry = Root->GetCachedGeometry();
        if (RootGeometry.GetLocalSize().X <= 0 || RootGeometry.GetLocalSize().Y <= 0)
            return;
        VisitLayoutGeometry(Root, RootGeometry, 0);
        bLayoutGeometryValid = LayoutGeometries.Contains(&Root.Get());
    }

    void VisitLayoutGeometry(const TSharedRef<SWidget>& Widget, const FGeometry& Geometry, int32 Depth)
    {
        if (Depth > 96 || LayoutGeometries.Contains(&Widget.Get())) return;
        LayoutGeometries.Add(&Widget.Get(), Geometry);
        FArrangedChildren ArrangedChildren(EVisibility::All, true);
        Widget->ArrangeChildren(Geometry, ArrangedChildren, true);
        for (int32 Index = 0; Index < ArrangedChildren.Num(); ++Index)
        {
            VisitLayoutGeometry(ArrangedChildren[Index].Widget, ArrangedChildren[Index].Geometry, Depth + 1);
        }
    }

    int32 TagCount(const TCHAR* Tag) const
    {
        const int32* Count = TagCounts.Find(FName(Tag));
        return Count ? *Count : 0;
    }

    TSharedPtr<SWidget> ClosestAncestorOfType(const TSharedPtr<SWidget>& Widget, const TCHAR* Type) const
    {
        TSharedPtr<SWidget> Result;
        const TArray<TSharedRef<SWidget>>* Path = Widget ? Paths.Find(Widget.Get()) : nullptr;
        if (!Path) return Result;
        for (int32 Index = Path->Num() - 2; Index >= 0; --Index)
        {
            if ((*Path)[Index]->GetType() == Type)
            {
                Result = (*Path)[Index];
                break;
            }
        }
        return Result;
    }

    TSharedRef<SWidget> Root;
    TSharedPtr<SWidget> Input;
    TSharedPtr<SWidget> Summary;
    TSharedPtr<SWidget> Generate;
    TSharedPtr<SWidget> RuleSection;
    TSharedPtr<SWidget> RuleQuery;
    TSharedPtr<SWidget> CopyTitle;
    TSharedPtr<SWidget> CopySection;
    TSharedPtr<SWidget> PanelScroll;
    TSharedPtr<SWidget> ScrollPanel;
    TSharedPtr<SWidget> RulesMaterial;
    TSharedPtr<SWidget> MainActions;
    TSharedPtr<SWidget> RuleActions;
    TMap<FName, int32> TagCounts;
    TMap<const SWidget*, TArray<TSharedRef<SWidget>>> Paths;
    TMap<const SWidget*, FGeometry> LayoutGeometries;
    bool bLayoutGeometryValid = false;
    int32 CopyTitleCount = 0;
    int32 RuleQueryCount = 0;
};

TSharedPtr<SWidget> FindProductPanel(const TSharedRef<SWidget>& Root, int32& PanelCount)
{
    TSharedPtr<SWidget> Found;
    PanelCount = 0;
    TFunction<void(const TSharedRef<SWidget>&, int32)> Visit;
    Visit = [&](const TSharedRef<SWidget>& Widget, int32 Depth)
    {
        if (Depth > 96) return;
        if (Widget->GetType() == FName(TEXT("SNodeForgePanel")))
        {
            ++PanelCount;
            Found = Widget;
        }
        FChildren* Children = Widget->GetChildren();
        for (int32 Index = 0; Children && Index < Children->Num(); ++Index)
        {
            Visit(Children->GetChildAt(Index), Depth + 1);
        }
    };
    Visit(Root, 0);
    return Found;
}

bool FitPanelWindow(const TSharedPtr<SWindow>& Window, const TSharedRef<SWidget>& Panel,
    int32 TargetWidth, int32 TargetHeight, int32 MaxAttempts, int32& AttemptsOut, bool& bSizePassed)
{
    AttemptsOut = 0;
    bSizePassed = false;
    if (!Window.IsValid()) return false;
    Window->SetSizingRule(ESizingRule::UserSized);
    for (int32 Attempt = 1; Attempt <= MaxAttempts; ++Attempt)
    {
        FSlateApplication::Get().ForceRedrawWindow(Window.ToSharedRef());
        const FVector2D PanelSize = Panel->GetCachedGeometry().GetLocalSize();
        AttemptsOut = Attempt;
        bSizePassed = FMath::Abs(PanelSize.X - TargetWidth) <= 2.0
            && FMath::Abs(PanelSize.Y - TargetHeight) <= 2.0;
        if (bSizePassed) return true;

        const float Scale = FSlateApplication::Get().GetApplicationScale() * Window->GetDPIScaleFactor();
        FVector2D ClientSize = Window->GetClientSizeInScreen();
        if (ClientSize.X <= 0 || ClientSize.Y <= 0)
            ClientSize = FVector2D(TargetWidth * Scale, TargetHeight * Scale);
        ClientSize += FVector2D((TargetWidth - PanelSize.X) * Scale,
            (TargetHeight - PanelSize.Y) * Scale);
        Window->Resize(ClientSize);
    }
    return bSizePassed;
}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FNodeForgePanelVisualTest, "NodeForge.PanelPresentation",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FNodeForgePanelVisualTest::RunTest(const FString& Parameters)
{
    FString Output, Preview, Root, CanonicalOutput, CanonicalPreview, Error;
    if (!NodeForgeTestPaths::TestRoot(TEXT("PanelPresentation"), Root, Error)
        || !FParse::Value(FCommandLine::Get(), TEXT("NFReport="), Output)
        || !FParse::Value(FCommandLine::Get(), TEXT("NFFixture="), Preview)
        || !NodeForgeTestPaths::Detail::Canonicalize(Output, CanonicalOutput, Error)
        || !NodeForgeTestPaths::Detail::Canonicalize(Preview, CanonicalPreview, Error)
        || !NodeForgeTestPaths::IsUnder(CanonicalOutput, Root / TEXT("Runs"))
        || !NodeForgeTestPaths::IsUnder(CanonicalPreview, Root / TEXT("Fixtures"))
        || IFileManager::Get().FileExists(*CanonicalOutput)
        || NodeForgePrototype::FileSha256(CanonicalPreview)
            != TEXT("da8944976e99e7842cfda1ebc6d9a274aaef48ad0cf37fe139cf764d11fa446e")
        || IsRunningCommandlet() || !FSlateApplication::IsInitialized())
    {
        AddError(Error.IsEmpty() ? TEXT("Initialized Editor Slate, exact NFFixture and fresh NFReport in PanelPresentation/Runs are required.") : Error);
        return false;
    }
    Output = CanonicalOutput;
    Preview = CanonicalPreview;
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(Output), true);

    const FString SourceHash = NodeForgePrototype::FileSha256(Preview);
    const TArray<FPanelCaseSpec> Cases = {
        {1000, 760, false}, {620, 760, false},
        {744, 624, false}, {620, 624, false},
        {744, 480, true}, {620, 480, true}
    };
    const TArray<FName> ExpectedMainTags = {
        FName(TEXT("NodeForge.RestoreInput")), FName(TEXT("NodeForge.PrepareCopy")),
        FName(TEXT("NodeForge.Preflight")), FName(TEXT("NodeForge.Generate"))
    };
    const TArray<FName> ExpectedCopyTags = {
        FName(TEXT("NodeForge.ExportGraph")), FName(TEXT("NodeForge.PreviewGraph")),
        FName(TEXT("NodeForge.Relayout"))
    };
    const TArray<FName> ExpectedRuleTags = {
        FName(TEXT("NodeForge.RulesMaterial")), FName(TEXT("NodeForge.RulesBlueprint")),
        FName(TEXT("NodeForge.Catalog")), FName(TEXT("NodeForge.InspectSelection")),
        FName(TEXT("NodeForge.CopySelectedForAi")), FName(TEXT("NodeForge.CopyReadOnly"))
    };
    // 90 frames at the 20 ms test cadence; 1.5 s is over ten times the
    // product's 0.14 s motion and leaves ample time for FInterpTo(15) settling.
    const int32 MaxSettleFrames = 90;
    const int32 MaxReviewFrames = 30;
    const double MaxSettleSeconds = 1.5;
    const int32 MaxFitAttempts = 8;
    const double ButtonOverlapTolerance = 1.0;
    const double ScrollTolerance = 1.5;
    const double PanelSizeTolerance = 2.0;

    const FString RunDir = FPaths::GetPath(Output);
    for (const FPanelCaseSpec& Case : Cases)
    {
        const FString Label = FString::Printf(TEXT("Panel%dx%d%s"), Case.Width, Case.Height,
            Case.bScrollEnd ? TEXT("ScrollEnd") : TEXT("Start"));
        const FString ReviewLabel = TEXT("Review") + Label;
        if (IFileManager::Get().FileExists(*(RunDir / (Label + TEXT(".png"))))
            || IFileManager::Get().FileExists(*(RunDir / (ReviewLabel + TEXT(".png"))))
            || IFileManager::Get().FileExists(*(RunDir / (Label + TEXT("-Start.png"))))
            || IFileManager::Get().FileExists(*(RunDir / (ReviewLabel + TEXT("-Start.png")))))
        {
            AddError(TEXT("Preserve existing screenshot."));
            return false;
        }
    }

    const TSharedPtr<FNodeForgeEditorControlService> ProductService = NodeForgePanel::GetProductService();
    if (!ProductService)
    {
        AddError(TEXT("NodeForge product service is unavailable for the production SDockTab host."));
        return false;
    }

    const FNodeForgeEditorState SavedProductState = ProductService->State();
    ProductService->MutableState().LastReportPath = Preview;
    ProductService->MutableState().ResultNotice.Empty();
    ProductService->MutableState().bResultInputBound = false;
    ProductService->MutableState().ResultRevision = ProductService->State().Input.Revision();
    TSharedPtr<FJsonObject> SeededReport;
    if (!ProductService->ReadCurrentReport(SeededReport) || !SeededReport.IsValid())
    {
        ProductService->MutableState() = SavedProductState;
        AddError(TEXT("Could not seed the production service with the fixture preview report."));
        return false;
    }

    const TSharedPtr<SDockTab> ExistingTab
        = FGlobalTabmanager::Get()->FindExistingLiveTab(FName(TEXT("NodeForge")));
    const FName TestTab(*FString::Printf(TEXT("NodeForgePanelTest%s"),
        *FGuid::NewGuid().ToString(EGuidFormats::Digits)));
    FGlobalTabmanager::Get()->RegisterNomadTabSpawner(TestTab, FOnSpawnTab::CreateLambda([](const FSpawnTabArgs&)
    {
        // This is the same factory used by the real NodeForge spawner.
        return SNew(SDockTab).TabRole(ETabRole::NomadTab)[NodeForgePanel::Create()];
    })).SetMenuType(ETabSpawnerMenuType::Hidden);

    TSharedPtr<SDockTab> Tab = FGlobalTabmanager::Get()->TryInvokeTab(TestTab);
    const TSharedPtr<SWindow> GlobalRootWindow = FGlobalTabmanager::Get()->GetRootWindow();
    TSharedPtr<SWindow> Window = Tab.IsValid() ? Tab->GetParentWindow() : nullptr;
    TSharedPtr<SWidget> ProductPanel;
    int32 ProductPanelCount = 0;
    if (Tab.IsValid() && Window.IsValid())
    {
        FSlateApplication::Get().ForceRedrawWindow(Window.ToSharedRef());
        ProductPanel = FindProductPanel(Tab->GetContent(), ProductPanelCount);
    }

    const bool bRealHostReady = Tab.IsValid() && Window.IsValid() && Window != GlobalRootWindow
        && ProductPanel.IsValid() && ProductPanelCount == 1;
    if (!bRealHostReady)
    {
        AddError(TEXT("The production NodeForgePanel::Create content was not hosted in a new non-root SDockTab window."));
    }

    TArray<TSharedPtr<FJsonValue>> Rows;
    TArray<TSharedPtr<FJsonValue>> ReviewRows;
    bool AllRealCasesPassed = bRealHostReady;

    auto MeasurePresentation = [&](FPanelProbe& Probe) -> FPresentationMetrics
    {
        FPresentationMetrics Metrics;
        Metrics.StructureFound = Probe.Discover();
        Metrics.MainButtons = Probe.GetGroupButtons(Probe.GetMainActions());
        Metrics.CopyButtons = Probe.GetGroupButtons(Probe.GetCopySection());
        Metrics.RuleButtons = Probe.GetGroupButtons(Probe.GetRuleActions());
        Metrics.MainTags = Probe.GetGroupTags(Metrics.MainButtons);
        Metrics.CopyTags = Probe.GetGroupTags(Metrics.CopyButtons);
        Metrics.RuleTags = Probe.GetGroupTags(Metrics.RuleButtons);
        Metrics.MainTagsExact = HasExactTags(Metrics.MainTags, ExpectedMainTags);
        Metrics.CopyTagsExact = HasExactTags(Metrics.CopyTags, ExpectedCopyTags);
        Metrics.RuleTagsExact = HasExactTags(Metrics.RuleTags, ExpectedRuleTags);

        TArray<TSharedPtr<SWidget>> AllButtons = Metrics.MainButtons;
        AllButtons.Append(Metrics.CopyButtons);
        AllButtons.Append(Metrics.RuleButtons);
        TArray<FString> Groups;
        for (int32 Index = 0; Index < Metrics.MainButtons.Num(); ++Index) Groups.Add(TEXT("Main"));
        for (int32 Index = 0; Index < Metrics.CopyButtons.Num(); ++Index) Groups.Add(TEXT("Copy"));
        for (int32 Index = 0; Index < Metrics.RuleButtons.Num(); ++Index) Groups.Add(TEXT("Rule"));

        Metrics.ButtonGeometryValid = AllButtons.Num() == 13
            && Metrics.MainTagsExact && Metrics.CopyTagsExact && Metrics.RuleTagsExact;
        for (int32 Index = 0; Index < AllButtons.Num(); ++Index)
        {
            const FVector2D Local = Probe.LayoutLocalSize(AllButtons[Index]);
            const FSlateRect LayoutRect = Probe.LayoutRectInPanel(AllButtons[Index].ToSharedRef());
            const FSlateRect CachedRect = Probe.CachedRectInPanel(AllButtons[Index].ToSharedRef());
            const bool GeometryValid = Local.X > 0 && Local.Y > 0
                && FMath::IsFinite(LayoutRect.Left) && FMath::IsFinite(LayoutRect.Top)
                && FMath::IsFinite(LayoutRect.Right) && FMath::IsFinite(LayoutRect.Bottom);
            Metrics.ButtonGeometryValid = Metrics.ButtonGeometryValid && GeometryValid;

            const FVector2D Offset = Probe.RenderOffset(AllButtons[Index].ToSharedRef());
            const auto ButtonValue = MakeShared<FJsonObject>();
            ButtonValue->SetStringField(TEXT("tag"), AllButtons[Index]->GetTag().ToString());
            ButtonValue->SetStringField(TEXT("group"), Groups[Index]);
            ButtonValue->SetBoolField(TEXT("visible"), Probe.VisibleInPanel(AllButtons[Index]));
            SetRectFields(ButtonValue, TEXT("cached"), CachedRect);
            SetRectFields(ButtonValue, TEXT("layout"), LayoutRect);
            SetRectDeltaFields(ButtonValue, TEXT("layoutMinusCached"), LayoutRect, CachedRect);
            // Legacy unprefixed fields remain cached-geometry diagnostics only.
            SetRectFields(ButtonValue, TEXT(""), CachedRect);
            ButtonValue->SetNumberField(TEXT("cachedRenderOffsetX"), Offset.X);
            ButtonValue->SetNumberField(TEXT("cachedRenderOffsetY"), Offset.Y);
            Metrics.Buttons.Add(MakeShared<FJsonValueObject>(ButtonValue));
        }

        for (int32 First = 0; First < AllButtons.Num(); ++First)
        {
            for (int32 Second = First + 1; Second < AllButtons.Num(); ++Second)
            {
                const FSlateRect A = Probe.LayoutRectInPanel(AllButtons[First].ToSharedRef());
                const FSlateRect B = Probe.LayoutRectInPanel(AllButtons[Second].ToSharedRef());
                const double OverlapWidth = FMath::Min(A.Right, B.Right) - FMath::Max(A.Left, B.Left);
                const double OverlapHeight = FMath::Min(A.Bottom, B.Bottom) - FMath::Max(A.Top, B.Top);
                if (OverlapWidth <= ButtonOverlapTolerance || OverlapHeight <= ButtonOverlapTolerance) continue;
                const double OverlapArea = OverlapWidth * OverlapHeight;
                ++Metrics.OverlapPairCount;
                Metrics.MaxOverlap = FMath::Max(Metrics.MaxOverlap, OverlapArea);
                Metrics.MaxOverlapWidth = FMath::Max(Metrics.MaxOverlapWidth, OverlapWidth);
                Metrics.MaxOverlapHeight = FMath::Max(Metrics.MaxOverlapHeight, OverlapHeight);
                const auto Pair = MakeShared<FJsonObject>();
                Pair->SetStringField(TEXT("firstGroup"), Groups[First]);
                Pair->SetStringField(TEXT("first"), AllButtons[First]->GetTag().ToString());
                Pair->SetStringField(TEXT("secondGroup"), Groups[Second]);
                Pair->SetStringField(TEXT("second"), AllButtons[Second]->GetTag().ToString());
                Pair->SetNumberField(TEXT("overlapWidth"), OverlapWidth);
                Pair->SetNumberField(TEXT("overlapHeight"), OverlapHeight);
                Pair->SetNumberField(TEXT("overlapArea"), OverlapArea);
                Metrics.OverlapPairs.Add(MakeShared<FJsonValueObject>(Pair));
            }
        }
        Metrics.ButtonGroupsDoNotOverlap = Metrics.ButtonGeometryValid && Metrics.OverlapPairCount == 0;

        struct FNonButton
        {
            const TCHAR* Name;
            TSharedPtr<SWidget> Widget;
        };
        const TArray<FNonButton> NonButtons = {
            {TEXT("input"), Probe.GetInput()},
            {TEXT("summary"), Probe.GetSummary()},
            {TEXT("ruleQuery"), Probe.GetRuleQuery()},
            {TEXT("copyTitle"), Probe.GetCopyTitle()},
            {TEXT("ruleSection"), Probe.GetRuleSection()}
        };
        for (const FNonButton& NonButton : NonButtons)
        {
            if (!NonButton.Widget) continue;
            const FSlateRect CachedRect = Probe.CachedRectInPanel(NonButton.Widget.ToSharedRef());
            const FSlateRect LayoutRect = Probe.LayoutRectInPanel(NonButton.Widget.ToSharedRef());
            const auto RectValue = MakeShared<FJsonObject>();
            RectValue->SetStringField(TEXT("name"), NonButton.Name);
            RectValue->SetBoolField(TEXT("visible"), Probe.VisibleInPanel(NonButton.Widget));
            SetRectFields(RectValue, TEXT("cached"), CachedRect);
            SetRectFields(RectValue, TEXT("layout"), LayoutRect);
            SetRectDeltaFields(RectValue, TEXT("layoutMinusCached"), LayoutRect, CachedRect);
            SetRectFields(RectValue, TEXT(""), CachedRect);
            Metrics.NonButtons.Add(MakeShared<FJsonValueObject>(RectValue));
        }

        for (int32 ButtonIndex = 0; ButtonIndex < AllButtons.Num(); ++ButtonIndex)
        {
            const FSlateRect ButtonRect = Probe.LayoutRectInPanel(AllButtons[ButtonIndex].ToSharedRef());
            for (const FNonButton& NonButton : NonButtons)
            {
                if (!NonButton.Widget) continue;
                const FSlateRect OtherRect = Probe.LayoutRectInPanel(NonButton.Widget.ToSharedRef());
                const double OverlapWidth = FMath::Min(ButtonRect.Right, OtherRect.Right)
                    - FMath::Max(ButtonRect.Left, OtherRect.Left);
                const double OverlapHeight = FMath::Min(ButtonRect.Bottom, OtherRect.Bottom)
                    - FMath::Max(ButtonRect.Top, OtherRect.Top);
                if (OverlapWidth <= ButtonOverlapTolerance || OverlapHeight <= ButtonOverlapTolerance) continue;
                const double OverlapArea = OverlapWidth * OverlapHeight;
                ++Metrics.NonButtonOverlapPairCount;
                Metrics.MaxNonButtonOverlap = FMath::Max(Metrics.MaxNonButtonOverlap, OverlapArea);
                const auto Pair = MakeShared<FJsonObject>();
                Pair->SetStringField(TEXT("button"), AllButtons[ButtonIndex]->GetTag().ToString());
                Pair->SetStringField(TEXT("nonButton"), NonButton.Name);
                Pair->SetNumberField(TEXT("overlapWidth"), OverlapWidth);
                Pair->SetNumberField(TEXT("overlapHeight"), OverlapHeight);
                Pair->SetNumberField(TEXT("overlapArea"), OverlapArea);
                Metrics.NonButtonOverlapPairs.Add(MakeShared<FJsonValueObject>(Pair));
            }
        }
        Metrics.NonButtonGroupsDoNotOverlap = NonButtons.Num() == 5
            && Metrics.NonButtons.Num() == 5 && Metrics.NonButtonOverlapPairCount == 0;

        const FSlateRect CopyTitleRect = Probe.GetCopyTitle()
            ? Probe.LayoutRectInPanel(Probe.GetCopyTitle().ToSharedRef()) : FSlateRect(0, 0, 0, 0);
        const FSlateRect RuleSectionRect = Probe.GetRuleSection()
            ? Probe.LayoutRectInPanel(Probe.GetRuleSection().ToSharedRef()) : FSlateRect(0, 0, 0, 0);
        const FSlateRect InputRect = Probe.GetInput()
            ? Probe.LayoutRectInPanel(Probe.GetInput().ToSharedRef()) : FSlateRect(0, 0, 0, 0);
        const FSlateRect RuleQueryRect = Probe.GetRuleQuery()
            ? Probe.LayoutRectInPanel(Probe.GetRuleQuery().ToSharedRef()) : FSlateRect(0, 0, 0, 0);

        auto GroupTopBottom = [](const TArray<TSharedPtr<SWidget>>& Group, FPanelProbe& P,
            double& OutTop, double& OutBottom)
        {
            OutTop = TNumericLimits<double>::Max();
            OutBottom = TNumericLimits<double>::Lowest();
            if (Group.IsEmpty()) return false;
            for (const TSharedPtr<SWidget>& Widget : Group)
            {
                const FSlateRect Rect = P.LayoutRectInPanel(Widget.ToSharedRef());
                OutTop = FMath::Min(OutTop, Rect.Top);
                OutBottom = FMath::Max(OutBottom, Rect.Bottom);
            }
            return true;
        };
        double CopyTop = 0, CopyBottom = 0, RuleTop = 0, RuleBottom = 0, MainTop = 0, MainBottom = 0;
        const bool CopyBounds = GroupTopBottom(Metrics.CopyButtons, Probe, CopyTop, CopyBottom);
        const bool RuleBounds = GroupTopBottom(Metrics.RuleButtons, Probe, RuleTop, RuleBottom);
        const bool MainBounds = GroupTopBottom(Metrics.MainButtons, Probe, MainTop, MainBottom);
        Metrics.CopyGroupOrdered = Metrics.CopyTagsExact && Metrics.RuleTagsExact && CopyBounds
            && CopyTop >= CopyTitleRect.Bottom - 1.0
            && CopyBottom <= RuleSectionRect.Top + 1.0;
        Metrics.RuleGroupOrdered = Metrics.RuleTagsExact && RuleBounds
            && RuleTop >= RuleQueryRect.Bottom - 1.0;
        Metrics.MainGroupOrdered = Metrics.MainTagsExact && MainBounds
            && MainTop >= InputRect.Bottom - 1.0
            && MainBottom <= CopyTitleRect.Top + 1.0;
        Metrics.MaxMotionOffset = Probe.ObserveButtonMotion().MaxButtonRenderOffset;
        return Metrics;
    };

    auto EvaluateCase = [&](const FPanelCaseSpec& Case, bool bDockTab, bool bDiagnosticOnly,
        const TSharedRef<SWidget>& Panel, const TSharedPtr<SWindow>& HostWindow,
        const TSharedPtr<SDockTab>& HostTab, const FString& Label, const FString& Png,
        int32 FitAttempts, bool bPanelSizePassed, bool& bPassedOut) -> TSharedPtr<FJsonObject>
    {
        const bool bScrollEnd = Case.bScrollEnd;
        FPanelProbe Probe(Panel);
        auto Capture = [&](const FString& Filename, FIntVector& Size, bool& Saved)
        {
            TArray<FColor> Pixels;
            Size = FIntVector(0, 0, 0);
            Saved = false;
            if (Filename.IsEmpty() || IFileManager::Get().FileExists(*Filename))
                return false;
            if (!FSlateApplication::Get().TakeScreenshot(Panel, Pixels, Size)
                || Size.X <= 0 || Size.Y <= 0 || Pixels.Num() != Size.X * Size.Y)
                return false;
            TArray64<uint8> Bytes;
            FImageUtils::PNGCompressImageArray(Size.X, Size.Y, Pixels, Bytes);
            Saved = Bytes.Num() > 0 && FFileHelper::SaveArrayToFile(Bytes, *Filename);
            return true;
        };
        bool bStructureFound = Probe.Discover();
        if (bStructureFound)
        {
            const auto Scroll = StaticCastSharedPtr<SScrollBox>(Probe.GetPanelScroll());
            Scroll->EndInertialScrolling();
            Scroll->ScrollToStart();
        }

        const FSettleTrace StartTrace = Probe.Stabilize(HostWindow.ToSharedRef(), bDockTab,
            bDockTab ? MaxSettleFrames : MaxReviewFrames,
            bDockTab ? MaxSettleSeconds : 0.0, bDockTab);
        const bool bStartConverged = StartTrace.bConverged;
        const bool bStartMotionSettled = StartTrace.bMotionSettled;
        bStructureFound = Probe.Discover();
        const FPresentationMetrics StartMetrics = MeasurePresentation(Probe);
        const FMotionObservation StartMotion = Probe.ObserveButtonMotion();
        const TSharedRef<FJsonObject> StartMotionDiagnostics = Probe.MotionDiagnostic();
        const TSharedRef<FJsonObject> StartContainers = MakeShared<FJsonObject>();
        StartContainers->SetObjectField(TEXT("mainActions"),
            Probe.ContainerDiagnostic(Probe.GetMainActions(), TEXT("main actions")));
        StartContainers->SetObjectField(TEXT("copySection"),
            Probe.ContainerDiagnostic(Probe.GetCopySection(), TEXT("copy section")));
        StartContainers->SetObjectField(TEXT("ruleActions"),
            Probe.ContainerDiagnostic(Probe.GetRuleActions(), TEXT("rule actions")));
        StartContainers->SetObjectField(TEXT("panelScroll"),
            Probe.ContainerDiagnostic(Probe.GetPanelScroll(), TEXT("panel scroll viewport")));
        StartContainers->SetObjectField(TEXT("scrollPanel"),
            Probe.ContainerDiagnostic(Probe.GetScrollPanel(), TEXT("scroll panel")));
        const TSharedRef<FJsonObject> StartCopyWrapDiagnostics = Probe.WrapDiagnostic(
            Probe.GetCopySection(), StartMetrics.CopyButtons, TEXT("NodeForge.CopySection"));
        const TSharedRef<FJsonObject> StartRuleWrapDiagnostics = Probe.WrapDiagnostic(
            Probe.GetRuleActions(), StartMetrics.RuleButtons, TEXT("rule actions"));
        const FString StartText = Probe.GetSummary()
            ? StaticCastSharedPtr<STextBlock>(Probe.GetSummary())->GetText().ToString() : FString();
        const double StartInputHeight = Probe.LayoutLocalSize(Probe.GetInput()).Y;
        const double StartSummaryHeight = Probe.LayoutLocalSize(Probe.GetSummary()).Y;
        const bool StartInputVisible = Probe.VisibleInPanel(Probe.GetInput());
        const bool StartGenerateVisible = Probe.VisibleInPanel(Probe.GetGenerate());
        const bool StartSummaryVisible = Probe.VisibleInPanel(Probe.GetSummary());
        const bool MainActionsFullyVisible = StartMetrics.MainTagsExact
            && Probe.ButtonsFullyVisible(StartMetrics.MainButtons, TSharedPtr<SWidget>());
        const bool MainGroupVisibleAtStart = StartMetrics.MainTagsExact
            && Probe.ButtonsFullyVisible(StartMetrics.MainButtons, Probe.GetPanelScroll());
        const bool CopyGroupVisibleAtStart = StartMetrics.CopyTagsExact
            && Probe.ButtonsFullyVisible(StartMetrics.CopyButtons, Probe.GetPanelScroll());
        const bool RuleGroupVisibleAtStart = StartMetrics.RuleTagsExact
            && Probe.ButtonsFullyVisible(StartMetrics.RuleButtons, Probe.GetPanelScroll());
        const bool AllButtonGroupsVisibleAtStart = MainGroupVisibleAtStart
            && CopyGroupVisibleAtStart && RuleGroupVisibleAtStart;

        double StartOffset = 0, StartOffsetOfEnd = 0, StartViewFraction = 1, StartPhysicalOffset = 0, StartContentHeight = 0;
        if (bStructureFound)
        {
            const auto Scroll = StaticCastSharedPtr<SScrollBox>(Probe.GetPanelScroll());
            StartOffset = Scroll->GetScrollOffset();
            StartOffsetOfEnd = Scroll->GetScrollOffsetOfEnd();
            StartViewFraction = Scroll->GetViewFraction();
            StartPhysicalOffset = StaticCastSharedPtr<SScrollPanel>(Probe.GetScrollPanel())->PhysicalOffset;
            StartContentHeight = Probe.GetScrollPanel()->GetDesiredSize().Y;
        }
        const bool StartContentFitsViewport = FMath::IsFinite(StartOffsetOfEnd)
            && StartOffsetOfEnd <= 1.0;
        const bool StartNoScrollPassed = !StartContentFitsViewport
            || (FMath::Abs(StartOffset) <= ScrollTolerance
                && FMath::Abs(StartPhysicalOffset) <= ScrollTolerance
                && AllButtonGroupsVisibleAtStart);
        const FVector2D StartPanelSize = Panel->GetCachedGeometry().GetLocalSize();
        const bool bStartPanelSizePassed = FMath::Abs(StartPanelSize.X - Case.Width) <= PanelSizeTolerance
            && FMath::Abs(StartPanelSize.Y - Case.Height) <= PanelSizeTolerance;
        const bool bStartPresentationPassed = StartMetrics.PresentationPassed();
        const bool bStartPassed = bStartConverged && bStructureFound && bStartPresentationPassed
            && StartInputVisible && StartGenerateVisible && StartSummaryVisible && MainActionsFullyVisible
            && StartInputHeight >= 160 && StartSummaryHeight > 0 && StartSummaryHeight <= 130
            && StartText.Len() <= 1200 && StartText.Contains(TEXT("差异预览完成"))
            && StartText.Contains(TEXT("尚未生成或修改资产"))
            && !StartText.Contains(TEXT("\"reportVersion\""))
            && SourceHash == NodeForgePrototype::FileSha256(Preview)
            && StartNoScrollPassed && bPanelSizePassed && bStartPanelSizePassed
            && (!bDockTab || bStartMotionSettled);

        const FString StartPng = bScrollEnd
            ? RunDir / (Label + TEXT("-Start.png")) : Png;
        FIntVector StartSize(0, 0, 0);
        bool bStartSaved = false;
        const bool bStartCaptured = Capture(StartPng, StartSize, bStartSaved);
        if ((!bStartCaptured || !bStartSaved) && !bDiagnosticOnly)
        {
            AddError(FString::Printf(TEXT("%s failed to save its Start screenshot."), *Label));
        }

        bool bScrollEndExecuted = false;
        FSettleTrace ScrollEndTrace;
        bool EndInputVisible = false, EndGenerateVisible = false, EndSummaryVisible = false, EndMainActionsVisible = false;
        FPresentationMetrics EndMetrics = StartMetrics;
        FMotionObservation EndMotion = StartMotion;
        TSharedRef<FJsonObject> EndMotionDiagnostics = StartMotionDiagnostics;
        TSharedRef<FJsonObject> EndContainers = MakeShared<FJsonObject>();
        EndContainers->SetObjectField(TEXT("mainActions"),
            Probe.ContainerDiagnostic(Probe.GetMainActions(), TEXT("main actions")));
        EndContainers->SetObjectField(TEXT("copySection"),
            Probe.ContainerDiagnostic(Probe.GetCopySection(), TEXT("copy section")));
        EndContainers->SetObjectField(TEXT("ruleActions"),
            Probe.ContainerDiagnostic(Probe.GetRuleActions(), TEXT("rule actions")));
        EndContainers->SetObjectField(TEXT("panelScroll"),
            Probe.ContainerDiagnostic(Probe.GetPanelScroll(), TEXT("panel scroll viewport")));
        EndContainers->SetObjectField(TEXT("scrollPanel"),
            Probe.ContainerDiagnostic(Probe.GetScrollPanel(), TEXT("scroll panel")));
        if (bScrollEnd && bStructureFound)
        {
            const auto Scroll = StaticCastSharedPtr<SScrollBox>(Probe.GetPanelScroll());
            Scroll->EndInertialScrolling();
            Scroll->ScrollToEnd();
            bScrollEndExecuted = true;
            ScrollEndTrace = Probe.Stabilize(HostWindow.ToSharedRef(), bDockTab,
                bDockTab ? MaxSettleFrames : MaxReviewFrames,
                bDockTab ? MaxSettleSeconds : 0.0, bDockTab);
            Probe.Discover();
            EndMetrics = MeasurePresentation(Probe);
            EndMotion = Probe.ObserveButtonMotion();
            EndMotionDiagnostics = Probe.MotionDiagnostic();
            EndContainers = MakeShared<FJsonObject>();
            EndContainers->SetObjectField(TEXT("mainActions"),
                Probe.ContainerDiagnostic(Probe.GetMainActions(), TEXT("main actions")));
            EndContainers->SetObjectField(TEXT("copySection"),
                Probe.ContainerDiagnostic(Probe.GetCopySection(), TEXT("copy section")));
            EndContainers->SetObjectField(TEXT("ruleActions"),
                Probe.ContainerDiagnostic(Probe.GetRuleActions(), TEXT("rule actions")));
            EndContainers->SetObjectField(TEXT("panelScroll"),
                Probe.ContainerDiagnostic(Probe.GetPanelScroll(), TEXT("panel scroll viewport")));
            EndContainers->SetObjectField(TEXT("scrollPanel"),
                Probe.ContainerDiagnostic(Probe.GetScrollPanel(), TEXT("scroll panel")));
            EndInputVisible = Probe.VisibleInPanel(Probe.GetInput());
            EndGenerateVisible = Probe.VisibleInPanel(Probe.GetGenerate());
            EndSummaryVisible = Probe.VisibleInPanel(Probe.GetSummary());
            EndMainActionsVisible = Probe.ButtonsFullyVisible(EndMetrics.MainButtons, Probe.GetPanelScroll());
        }

        double Offset = StartOffset, OffsetOfEnd = StartOffsetOfEnd, ViewFraction = StartViewFraction;
        double PhysicalOffset = StartPhysicalOffset, ViewOffsetFraction = 0, ContentHeight = StartContentHeight;
        double ViewportTop = 0, ViewportBottom = 0, TailBottom = 0;
        if (bStructureFound)
        {
            const auto Scroll = StaticCastSharedPtr<SScrollBox>(Probe.GetPanelScroll());
            Offset = Scroll->GetScrollOffset();
            OffsetOfEnd = Scroll->GetScrollOffsetOfEnd();
            ViewFraction = Scroll->GetViewFraction();
            ViewOffsetFraction = Scroll->GetViewOffsetFraction();
            PhysicalOffset = StaticCastSharedPtr<SScrollPanel>(Probe.GetScrollPanel())->PhysicalOffset;
            ContentHeight = Probe.GetScrollPanel()->GetDesiredSize().Y;
            const FSlateRect View = Probe.LayoutRectInPanel(Probe.GetPanelScroll().ToSharedRef());
            const FSlateRect RuleRect = Probe.GetRuleActions()
                ? Probe.LayoutRectInPanel(Probe.GetRuleActions().ToSharedRef()) : FSlateRect(0, 0, 0, 0);
            ViewportTop = View.Top;
            ViewportBottom = View.Bottom;
            TailBottom = RuleRect.Bottom;
        }

        const bool TailButtonsVisible = EndMetrics.RuleTagsExact
            && Probe.ButtonsFullyVisible(EndMetrics.RuleButtons, Probe.GetPanelScroll());
        const bool bScrollEndPassed = FMath::IsFinite(Offset) && FMath::IsFinite(OffsetOfEnd)
            && FMath::IsFinite(ViewFraction) && FMath::IsFinite(PhysicalOffset)
            && FMath::IsFinite(ViewOffsetFraction) && FMath::IsFinite(ContentHeight)
            && ScrollEndTrace.bConverged && Offset >= 0 && OffsetOfEnd > 0.5 && PhysicalOffset > 0.5
            && ContentHeight > 0 && ViewportBottom > ViewportTop
            && FMath::Abs(PhysicalOffset - OffsetOfEnd) <= ScrollTolerance
            && ViewFraction > 0 && ViewFraction <= 1
            && ViewOffsetFraction >= 0 && ViewOffsetFraction <= 1
            && FMath::Abs(ViewOffsetFraction - (1.0 - ViewFraction)) * ContentHeight <= ScrollTolerance
            && FMath::Abs(TailBottom - ViewportBottom) <= ScrollTolerance
            && TailBottom >= ViewportTop
            && EndMetrics.RuleButtons.Num() == 6 && TailButtonsVisible
            && EndMetrics.PresentationPassed();
        const FVector2D FinalPanelSize = Panel->GetCachedGeometry().GetLocalSize();
        const bool bFinalPanelSizePassed = FMath::Abs(FinalPanelSize.X - Case.Width) <= PanelSizeTolerance
            && FMath::Abs(FinalPanelSize.Y - Case.Height) <= PanelSizeTolerance;
        const bool bEffectivePanelSizePassed = bPanelSizePassed && bFinalPanelSizePassed;
        FIntVector Size(0, 0, 0);
        bool bSaved = false;
        bool bCaptured = false;
        if (bScrollEnd)
        {
            bCaptured = Capture(Png, Size, bSaved);
        }
        else
        {
            Size = StartSize;
            bSaved = bStartSaved;
            bCaptured = bStartCaptured;
        }
        const FPresentationMetrics& FinalMetrics = bScrollEnd ? EndMetrics : StartMetrics;
        const bool bPassed = bStartPassed && bStartCaptured && bStartSaved && bCaptured && bSaved
            && FinalMetrics.PresentationPassed() && bEffectivePanelSizePassed
            && (!bScrollEnd || (bScrollEndExecuted && bScrollEndPassed
                && ScrollEndTrace.bMotionSettled));
        bPassedOut = bPassed;

        if (!bDiagnosticOnly)
        {
            TestTrue(Label, bPassed);
        }

        TArray<TSharedPtr<FJsonValue>> TailButtons;
        for (const TSharedPtr<SWidget>& Button : EndMetrics.RuleButtons)
        {
            const FSlateRect CachedRect = Probe.CachedRectInPanel(Button.ToSharedRef());
            const FSlateRect LayoutRect = Probe.LayoutRectInPanel(Button.ToSharedRef());
            const auto Value = MakeShared<FJsonObject>();
            Value->SetStringField(TEXT("tag"), Button->GetTag().ToString());
            Value->SetBoolField(TEXT("visible"), Probe.VisibleInPanel(Button)
                && Probe.GetPanelScroll()
                && Probe.ButtonsFullyVisible({Button}, Probe.GetPanelScroll()));
            SetRectFields(Value, TEXT("cached"), CachedRect);
            SetRectFields(Value, TEXT("layout"), LayoutRect);
            SetRectDeltaFields(Value, TEXT("layoutMinusCached"), LayoutRect, CachedRect);
            SetRectFields(Value, TEXT(""), LayoutRect);
            TailButtons.Add(MakeShared<FJsonValueObject>(Value));
        }

        const TSharedRef<FJsonObject> Item = MakeShared<FJsonObject>();
        Item->SetStringField(TEXT("case"), Label);
        Item->SetBoolField(TEXT("passed"), bPassed);
        Item->SetStringField(TEXT("captureRole"), bScrollEnd ? TEXT("ScrollEnd") : TEXT("Start"));
        Item->SetBoolField(TEXT("diagnosticOnly"), bDiagnosticOnly);
        Item->SetBoolField(TEXT("countsTowardPass"), !bDiagnosticOnly);
        Item->SetStringField(TEXT("hostType"), bDockTab ? TEXT("SDockTab") : TEXT("SWindow"));
        Item->SetBoolField(TEXT("realDockTab"), bDockTab);
        Item->SetStringField(TEXT("constructionFactory"), bDockTab
            ? TEXT("NodeForgePanel::Create") : TEXT("NodeForgePanel::CreateForReview"));
        Item->SetStringField(TEXT("tabRole"), bDockTab ? TEXT("NomadTab") : TEXT("None"));
        Item->SetBoolField(TEXT("captured"), bCaptured);
        Item->SetStringField(TEXT("png"), Png);
        Item->SetBoolField(TEXT("startCaptured"), bStartCaptured);
        Item->SetBoolField(TEXT("startSaved"), bStartSaved);
        Item->SetStringField(TEXT("startPng"), StartPng);
        Item->SetNumberField(TEXT("startPixelWidth"), StartSize.X);
        Item->SetNumberField(TEXT("startPixelHeight"), StartSize.Y);
        Item->SetNumberField(TEXT("pixelWidth"), Size.X);
        Item->SetNumberField(TEXT("pixelHeight"), Size.Y);
        Item->SetNumberField(TEXT("requestedClientWidth"), Case.Width);
        Item->SetNumberField(TEXT("requestedClientHeight"), Case.Height);
        Item->SetNumberField(TEXT("requestedPanelWidth"), Case.Width);
        Item->SetNumberField(TEXT("requestedPanelHeight"), Case.Height);
        Item->SetNumberField(TEXT("panelSizeTolerance"), PanelSizeTolerance);
        Item->SetBoolField(TEXT("panelSizePassed"), bEffectivePanelSizePassed);
        Item->SetBoolField(TEXT("fitPanelSizePassed"), bPanelSizePassed);
        Item->SetBoolField(TEXT("finalPanelSizePassed"), bFinalPanelSizePassed);
        Item->SetNumberField(TEXT("actualPanelWidth"), FinalPanelSize.X);
        Item->SetNumberField(TEXT("actualPanelHeight"), FinalPanelSize.Y);
        Item->SetNumberField(TEXT("actualWindowClientWidth"), HostWindow->GetClientSizeInScreen().X
            / FMath::Max(0.001f, FSlateApplication::Get().GetApplicationScale()
                * HostWindow->GetDPIScaleFactor()));
        Item->SetNumberField(TEXT("actualWindowClientHeight"), HostWindow->GetClientSizeInScreen().Y
            / FMath::Max(0.001f, FSlateApplication::Get().GetApplicationScale()
                * HostWindow->GetDPIScaleFactor()));
        Item->SetNumberField(TEXT("actualWindowClientScreenWidth"), HostWindow->GetClientSizeInScreen().X);
        Item->SetNumberField(TEXT("actualWindowClientScreenHeight"), HostWindow->GetClientSizeInScreen().Y);
        Item->SetNumberField(TEXT("dpiScale"), HostWindow->GetDPIScaleFactor());
        Item->SetNumberField(TEXT("slateScale"), FSlateApplication::Get().GetApplicationScale());
        Item->SetNumberField(TEXT("fitAttempts"), FitAttempts);
        if (HostTab.IsValid())
        {
            Item->SetNumberField(TEXT("tabContentWidth"),
                HostTab->GetContent()->GetCachedGeometry().GetLocalSize().X);
            Item->SetNumberField(TEXT("tabContentHeight"),
                HostTab->GetContent()->GetCachedGeometry().GetLocalSize().Y);
        }
        Item->SetNumberField(TEXT("inputHeight"), StartInputHeight);
        Item->SetNumberField(TEXT("minimumInputHeight"), 160);
        Item->SetBoolField(TEXT("panelScrollFound"),
            Probe.GetPanelScroll() && Probe.GetPanelScroll()->GetType() == TEXT("SScrollBox"));
        Item->SetBoolField(TEXT("structureFound"), bStructureFound);
        Item->SetBoolField(TEXT("startLayoutConverged"), bStartConverged);
        Item->SetNumberField(TEXT("startLayoutStableFrames"), StartTrace.StableFrames);
        Item->SetNumberField(TEXT("startSettleFrames"), StartTrace.Frames);
        Item->SetNumberField(TEXT("startSettleElapsedSeconds"), StartTrace.ElapsedSeconds);
        Item->SetBoolField(TEXT("startMotionSettled"), bStartMotionSettled);
        Item->SetBoolField(TEXT("startMotionObservable"), StartMotion.bMotionObservable);
        Item->SetNumberField(TEXT("startObservableMotionButtonCount"), StartMotion.ObservableButtonCount);
        Item->SetNumberField(TEXT("startUnobservableMotionButtonCount"), StartMotion.UnobservableButtonCount);
        Item->SetNumberField(TEXT("startMaxObservableButtonRenderOffset"), StartMotion.MaxButtonRenderOffset);
        Item->SetObjectField(TEXT("startSettleTrace"), StartTrace.ToJson());
        StartMetrics.AddToJson(Item, TEXT("start"));
        Item->SetObjectField(TEXT("startMotionDiagnostics"), StartMotionDiagnostics);
        Item->SetObjectField(TEXT("startContainers"), StartContainers);
        Item->SetObjectField(TEXT("startCopyWrapDiagnostics"), StartCopyWrapDiagnostics);
        Item->SetObjectField(TEXT("startRuleWrapDiagnostics"), StartRuleWrapDiagnostics);
        Item->SetBoolField(TEXT("endExecuted"), bScrollEndExecuted);
        if (bScrollEndExecuted)
        {
            EndMetrics.AddToJson(Item, TEXT("end"));
            Item->SetObjectField(TEXT("endMotionDiagnostics"), EndMotionDiagnostics);
            Item->SetObjectField(TEXT("endContainers"), EndContainers);
            Item->SetObjectField(TEXT("endCopyWrapDiagnostics"), Probe.WrapDiagnostic(
                Probe.GetCopySection(), EndMetrics.CopyButtons, TEXT("NodeForge.CopySection")));
            Item->SetObjectField(TEXT("endRuleWrapDiagnostics"), Probe.WrapDiagnostic(
                Probe.GetRuleActions(), EndMetrics.RuleButtons, TEXT("rule actions")));
            Item->SetBoolField(TEXT("endMotionObservable"), EndMotion.bMotionObservable);
            Item->SetNumberField(TEXT("endObservableMotionButtonCount"), EndMotion.ObservableButtonCount);
            Item->SetNumberField(TEXT("endUnobservableMotionButtonCount"), EndMotion.UnobservableButtonCount);
            Item->SetNumberField(TEXT("endMaxObservableButtonRenderOffset"), EndMotion.MaxButtonRenderOffset);
        }
        Item->SetBoolField(TEXT("layoutConverged"), bScrollEnd ? ScrollEndTrace.bConverged : bStartConverged);
        Item->SetNumberField(TEXT("layoutStableFrames"),
            bScrollEnd ? ScrollEndTrace.StableFrames : StartTrace.StableFrames);
        Item->SetNumberField(TEXT("layoutSettleFrames"),
            bScrollEnd ? ScrollEndTrace.Frames : StartTrace.Frames);
        Item->SetBoolField(TEXT("scrollEndMotionSettled"), ScrollEndTrace.bMotionSettled);
        Item->SetNumberField(TEXT("layoutSettleMaxFrames"), MaxSettleFrames);
        Item->SetNumberField(TEXT("layoutSettleMaxSeconds"), MaxSettleSeconds);
        Item->SetNumberField(TEXT("layoutGeometryTolerance"), FPanelProbe::LayoutTolerance);
        Item->SetBoolField(TEXT("scrollEndRequested"), bScrollEnd);
        Item->SetBoolField(TEXT("scrollEndExecuted"), bScrollEndExecuted);
        Item->SetBoolField(TEXT("scrollEndLayoutConverged"), ScrollEndTrace.bConverged);
        Item->SetNumberField(TEXT("scrollEndLayoutStableFrames"), ScrollEndTrace.StableFrames);
        Item->SetNumberField(TEXT("scrollEndSettleFrames"), ScrollEndTrace.Frames);
        Item->SetNumberField(TEXT("scrollEndSettleElapsedSeconds"), ScrollEndTrace.ElapsedSeconds);
        if (bScrollEnd)
        {
            Item->SetObjectField(TEXT("scrollEndSettleTrace"), ScrollEndTrace.ToJson());
        }
        Item->SetBoolField(TEXT("startPositionPassed"), bStartPassed);
        Item->SetBoolField(TEXT("scrollEndPassed"), bScrollEndPassed);
        Item->SetBoolField(TEXT("scrollEndCaptured"), bScrollEnd && bCaptured);
        Item->SetBoolField(TEXT("scrollEndSaved"), bScrollEnd && bSaved);
        Item->SetNumberField(TEXT("mainButtonCount"), StartMetrics.MainButtons.Num());
        Item->SetNumberField(TEXT("copyButtonCount"), StartMetrics.CopyButtons.Num());
        Item->SetBoolField(TEXT("mainActionsFullyVisible"), MainActionsFullyVisible);
        Item->SetNumberField(TEXT("startScrollOffset"), StartOffset);
        Item->SetNumberField(TEXT("startScrollOffsetOfEnd"), StartOffsetOfEnd);
        Item->SetNumberField(TEXT("startScrollPhysicalOffset"), StartPhysicalOffset);
        Item->SetNumberField(TEXT("startScrollContentHeight"), StartContentHeight);
        Item->SetBoolField(TEXT("startContentFitsViewport"), StartContentFitsViewport);
        Item->SetBoolField(TEXT("allButtonGroupsVisibleAtStart"), AllButtonGroupsVisibleAtStart);
        Item->SetBoolField(TEXT("startNoScrollPassed"), StartNoScrollPassed);
        if (Probe.GetPanelScroll())
            SetRectFields(Item, TEXT("startViewport"),
                Probe.LayoutRectInPanel(Probe.GetPanelScroll().ToSharedRef()));
        if (Probe.GetRuleActions())
            SetRectFields(Item, TEXT("startRuleActions"),
                Probe.LayoutRectInPanel(Probe.GetRuleActions().ToSharedRef()));
        if (Probe.GetMainActions())
            SetRectFields(Item, TEXT("startMainActions"),
                Probe.LayoutRectInPanel(Probe.GetMainActions().ToSharedRef()));
        if (Probe.GetCopySection())
            SetRectFields(Item, TEXT("startCopySection"),
                Probe.LayoutRectInPanel(Probe.GetCopySection().ToSharedRef()));
        Item->SetNumberField(TEXT("scrollOffset"), Offset);
        Item->SetNumberField(TEXT("scrollOffsetOfEnd"), OffsetOfEnd);
        Item->SetNumberField(TEXT("scrollViewFraction"), ViewFraction);
        Item->SetNumberField(TEXT("scrollDesiredOffset"), Offset);
        Item->SetNumberField(TEXT("scrollPhysicalOffset"), PhysicalOffset);
        Item->SetNumberField(TEXT("scrollViewOffsetFraction"), ViewOffsetFraction);
        Item->SetNumberField(TEXT("scrollContentHeight"), ContentHeight);
        Item->SetNumberField(TEXT("scrollViewportTop"), ViewportTop);
        Item->SetNumberField(TEXT("scrollViewportBottom"), ViewportBottom);
        Item->SetNumberField(TEXT("scrollTailBottom"), TailBottom);
        Item->SetNumberField(TEXT("tailButtonCount"), EndMetrics.RuleButtons.Num());
        Item->SetBoolField(TEXT("tailButtonsFullyVisible"), TailButtonsVisible);
        Item->SetArrayField(TEXT("tailButtons"), TailButtons);
        Item->SetArrayField(TEXT("buttons"), FinalMetrics.Buttons);
        Item->SetArrayField(TEXT("nonButtons"), FinalMetrics.NonButtons);
        Item->SetArrayField(TEXT("overlapPairs"), FinalMetrics.OverlapPairs);
        Item->SetArrayField(TEXT("nonButtonOverlapPairs"), FinalMetrics.NonButtonOverlapPairs);
        Item->SetBoolField(TEXT("copyGroupAfterTitleBeforeRuleSection"),
            FinalMetrics.CopyGroupOrdered);
        Item->SetBoolField(TEXT("ruleGroupAfterQuery"), FinalMetrics.RuleGroupOrdered);
        Item->SetBoolField(TEXT("mainGroupAfterInputBeforeCopyTitle"),
            FinalMetrics.MainGroupOrdered);
        Item->SetBoolField(TEXT("buttonGeometryValid"), FinalMetrics.ButtonGeometryValid);
        Item->SetBoolField(TEXT("buttonGroupsDoNotOverlap"), FinalMetrics.ButtonGroupsDoNotOverlap);
        Item->SetBoolField(TEXT("nonButtonGroupsDoNotOverlap"), FinalMetrics.NonButtonGroupsDoNotOverlap);
        Item->SetNumberField(TEXT("buttonOverlapTolerance"), ButtonOverlapTolerance);
        Item->SetNumberField(TEXT("overlapPairCount"), FinalMetrics.OverlapPairCount);
        Item->SetNumberField(TEXT("nonButtonOverlapPairCount"), FinalMetrics.NonButtonOverlapPairCount);
        Item->SetNumberField(TEXT("maxOverlap"),
            FMath::Max(FinalMetrics.MaxOverlap, FinalMetrics.MaxNonButtonOverlap));
        Item->SetNumberField(TEXT("maxButtonOverlap"), FinalMetrics.MaxOverlap);
        Item->SetNumberField(TEXT("maxNonButtonOverlap"), FinalMetrics.MaxNonButtonOverlap);
        Item->SetNumberField(TEXT("maxOverlapWidth"), FinalMetrics.MaxOverlapWidth);
        Item->SetNumberField(TEXT("maxOverlapHeight"), FinalMetrics.MaxOverlapHeight);
        Item->SetNumberField(TEXT("maxMotionOffset"), FinalMetrics.MaxMotionOffset);
        Item->SetArrayField(TEXT("mainButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : Probe.GetGroupTags(StartMetrics.MainButtons))
                Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetArrayField(TEXT("copyButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : Probe.GetGroupTags(StartMetrics.CopyButtons))
                Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetArrayField(TEXT("tailButtonTags"), [&]()
        {
            TArray<TSharedPtr<FJsonValue>> Values;
            for (const FName& Tag : Probe.GetGroupTags(EndMetrics.RuleButtons))
                Values.Add(MakeShared<FJsonValueString>(Tag.ToString()));
            return Values;
        }());
        Item->SetObjectField(TEXT("motionDiagnostics"), Probe.MotionDiagnostic());
        Item->SetObjectField(TEXT("copyWrapDiagnostics"), Probe.WrapDiagnostic(
            Probe.GetCopySection(), EndMetrics.CopyButtons, TEXT("NodeForge.CopySection")));
        Item->SetObjectField(TEXT("ruleWrapDiagnostics"), Probe.WrapDiagnostic(
            Probe.GetRuleActions(), EndMetrics.RuleButtons, TEXT("rule actions")));
        Item->SetNumberField(TEXT("reportTimeSeconds"), FSlateApplication::Get().GetCurrentTime());
        if (bDockTab)
        {
            Item->SetBoolField(TEXT("tabClosed"), false);
        }
        Item->SetNumberField(TEXT("summaryHeight"), StartSummaryHeight);
        Item->SetNumberField(TEXT("summaryCharacters"), StartText.Len());
        Item->SetBoolField(TEXT("inputVisibleAtStart"), StartInputVisible);
        Item->SetBoolField(TEXT("generateVisibleAtStart"), StartGenerateVisible);
        Item->SetBoolField(TEXT("summaryVisibleAtStart"), StartSummaryVisible);
        Item->SetBoolField(TEXT("summaryContainsPulseSpeed"), StartText.Contains(TEXT("PulseSpeed")));
        Item->SetStringField(TEXT("summary"), StartText);
        if (bScrollEnd)
        {
            Item->SetStringField(TEXT("scrollEndPng"), Png);
            Item->SetNumberField(TEXT("scrollEndPixelWidth"), Size.X);
            Item->SetNumberField(TEXT("scrollEndPixelHeight"), Size.Y);
            Item->SetBoolField(TEXT("inputVisibleAtScrollEnd"), EndInputVisible);
            Item->SetBoolField(TEXT("generateVisibleAtScrollEnd"), EndGenerateVisible);
            Item->SetBoolField(TEXT("summaryVisibleAtScrollEnd"), EndSummaryVisible);
            Item->SetBoolField(TEXT("mainActionsFullyVisibleAtScrollEnd"), EndMainActionsVisible);
            if (Probe.GetPanelScroll())
                SetRectFields(Item, TEXT("endViewport"),
                    Probe.LayoutRectInPanel(Probe.GetPanelScroll().ToSharedRef()));
            if (Probe.GetRuleActions())
                SetRectFields(Item, TEXT("endRuleActions"),
                    Probe.LayoutRectInPanel(Probe.GetRuleActions().ToSharedRef()));
            if (Probe.GetMainActions())
                SetRectFields(Item, TEXT("endMainActions"),
                    Probe.LayoutRectInPanel(Probe.GetMainActions().ToSharedRef()));
            if (Probe.GetCopySection())
                SetRectFields(Item, TEXT("endCopySection"),
                    Probe.LayoutRectInPanel(Probe.GetCopySection().ToSharedRef()));
        }
        return Item;
    };

    auto ResetRealCaseToStart = [&](const TSharedRef<SWidget>& Panel,
        const TSharedRef<SWindow>& Window) -> FSettleTrace
    {
        FPanelProbe Probe(Panel);
        FSettleTrace Trace;
        if (!Probe.Discover())
        {
            return Trace;
        }
        const auto Scroll = StaticCastSharedPtr<SScrollBox>(Probe.GetPanelScroll());
        Scroll->EndInertialScrolling();
        Scroll->ScrollToStart();
        Trace = Probe.Stabilize(Window, true, MaxSettleFrames, MaxSettleSeconds, true);
        if (!Probe.Discover())
        {
            Trace.bSettled = false;
            return Trace;
        }
        Trace.bSettled = Trace.bSettled
            && FMath::Abs(Trace.FinalScrollDesiredOffset) <= ScrollTolerance
            && FMath::Abs(Trace.FinalScrollPhysicalOffset) <= ScrollTolerance;
        return Trace;
    };

    int32 RealCaseCount = 0;
    if (bRealHostReady)
    {
        const TSharedRef<SWidget> Panel = ProductPanel.ToSharedRef();
        for (const FPanelCaseSpec& Case : Cases)
        {
            const FString Label = FString::Printf(TEXT("Panel%dx%d%s"), Case.Width, Case.Height,
                Case.bScrollEnd ? TEXT("ScrollEnd") : TEXT("Start"));
            const FString Png = RunDir / (Label + TEXT(".png"));
            int32 FitAttempts = 0;
            bool bPanelSizePassed = false;
            const FSettleTrace ResetTrace = ResetRealCaseToStart(Panel, Window.ToSharedRef());
            const bool bResetSettled = ResetTrace.bSettled;
            FitPanelWindow(Window, Panel, Case.Width, Case.Height, MaxFitAttempts,
                FitAttempts, bPanelSizePassed);
            bool bCasePassed = false;
            TSharedPtr<FJsonObject> Item = EvaluateCase(Case, true, false, Panel, Window, Tab,
                Label, Png, FitAttempts, bPanelSizePassed, bCasePassed);
            Item->SetObjectField(TEXT("preCaseScrollResetTrace"), ResetTrace.ToJson());
            Item->SetBoolField(TEXT("preCaseScrollResetPassed"), bResetSettled);
            TestTrue(Label + TEXT(".PreCaseScrollReset"), bResetSettled);
            bCasePassed = bCasePassed && bResetSettled;
            Item->SetBoolField(TEXT("productionPanelCount"), ProductPanelCount == 1);
            Item->SetBoolField(TEXT("preExistingProductionTabPreserved"),
                ExistingTab == FGlobalTabmanager::Get()->FindExistingLiveTab(FName(TEXT("NodeForge"))));
            Rows.Add(MakeShared<FJsonValueObject>(Item));
            ++RealCaseCount;
            AllRealCasesPassed = AllRealCasesPassed && bCasePassed;
        }
    }

    for (const FPanelCaseSpec& Case : Cases)
    {
        const FString Label = FString::Printf(TEXT("ReviewPanel%dx%d%s"), Case.Width, Case.Height,
            Case.bScrollEnd ? TEXT("ScrollEnd") : TEXT("Start"));
        const FString Png = RunDir / (Label + TEXT(".png"));
        const TSharedRef<SWidget> ReviewPanel = NodeForgePanel::CreateForReview(Preview);
        const TSharedRef<SWindow> ReviewWindow = SNew(SWindow)
            .Title(FText::FromString(TEXT("NodeForge UI review diagnostic")))
            .ClientSize(FVector2D(Case.Width, Case.Height))
            .SizingRule(ESizingRule::FixedSize)
            .AutoCenter(EAutoCenter::None)
            .ScreenPosition(FVector2D(0, 0))
            .FocusWhenFirstShown(false)
            .ActivationPolicy(EWindowActivationPolicy::Never)
            .SupportsMaximize(false)
            .SupportsMinimize(false)
            [ReviewPanel];
        FSlateApplication::Get().AddWindow(ReviewWindow, true);
        FSlateApplication::Get().ForceRedrawWindow(ReviewWindow);
        const bool bPanelSizePassed = FMath::Abs(
            ReviewPanel->GetCachedGeometry().GetLocalSize().X - Case.Width) <= PanelSizeTolerance
            && FMath::Abs(ReviewPanel->GetCachedGeometry().GetLocalSize().Y - Case.Height)
                <= PanelSizeTolerance;
        bool bReviewPassed = false;
        TSharedPtr<FJsonObject> Item = EvaluateCase(Case, false, true, ReviewPanel,
            ReviewWindow, nullptr, Label, Png, 0, bPanelSizePassed, bReviewPassed);
        Item->SetBoolField(TEXT("reviewDiagnosticDoesNotCount"), true);
        ReviewRows.Add(MakeShared<FJsonValueObject>(Item));
        FSlateApplication::Get().RequestDestroyWindow(ReviewWindow);
        FSlateApplication::Get().Tick();
    }

    bool bTabClosed = true;
    bool bTabCloseAccepted = true;
    if (Tab.IsValid())
    {
        bTabCloseAccepted = Tab->RequestCloseTab();
        FSlateApplication::Get().Tick();
        bTabClosed = !FGlobalTabmanager::Get()->FindExistingLiveTab(TestTab).IsValid();
        if (!bTabCloseAccepted || !bTabClosed)
        {
            AddError(TEXT("The test-created SDockTab did not close cleanly."));
        }
        for (const TSharedPtr<FJsonValue>& Row : Rows)
        {
            if (Row.IsValid() && Row->Type == EJson::Object)
                Row->AsObject()->SetBoolField(TEXT("tabClosed"), bTabClosed);
        }
    }
    FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(TestTab);
    const bool bExistingTabPreserved
        = ExistingTab == FGlobalTabmanager::Get()->FindExistingLiveTab(FName(TEXT("NodeForge")));
    if (!bExistingTabPreserved)
    {
        AddError(TEXT("The pre-existing production NodeForge tab identity changed unexpectedly."));
    }

    ProductService->MutableState() = SavedProductState;
    const FNodeForgeEditorState& RestoredState = ProductService->State();
    const bool bProductStateRestored = RestoredState.LastReportPath == SavedProductState.LastReportPath
        && RestoredState.ResultText == SavedProductState.ResultText
        && RestoredState.ResultNotice == SavedProductState.ResultNotice
        && RestoredState.bResultInputBound == SavedProductState.bResultInputBound
        && RestoredState.ResultRevision == SavedProductState.ResultRevision;
    if (!bProductStateRestored)
    {
        AddError(TEXT("The NodeForge product service state was not restored after the panel test."));
    }

    const TSharedRef<FJsonObject> Report = MakeShared<FJsonObject>();
    Report->SetStringField(TEXT("test"), TEXT("NodeForge.PanelPresentation"));
    Report->SetStringField(TEXT("status"), HasAnyErrors() ? TEXT("failed") : TEXT("passed"));
    Report->SetStringField(TEXT("hostChoice"),
        TEXT("Formal NodeForgePanel::Create() in a unique hidden Nomad SDockTab; the product service is temporarily seeded with the fixture and restored. CreateForReview fixed SWindow cases remain diagnostics only."));
    Report->SetStringField(TEXT("reviewHost"),
        TEXT("CreateForReview + fixed SWindow; six diagnostic cases with Review-prefixed PNG names; never counted toward pass."));
    Report->SetStringField(TEXT("rootCauseFinding"),
        TEXT("SPanel can cull children that do not intersect its paint clipping rect, and SWidget writes cached geometry only when Paint runs. E9 therefore computes fresh layout geometry by recursively calling ArrangeChildren from the panel root, uses that geometry for all overlap, order, viewport and visibility decisions, and keeps cached geometry only as diagnostic deltas. SNodeForgeMotion render offsets are used only for buttons that intersect the current layout viewport because off-viewport widgets may not have been painted or ticked recently."));
    Report->SetStringField(TEXT("sourceReport"), Preview);
    Report->SetBoolField(TEXT("sourceReportUnchanged"), SourceHash == NodeForgePrototype::FileSha256(Preview));
    Report->SetArrayField(TEXT("cases"), Rows);
    Report->SetArrayField(TEXT("reviewDiagnostics"), ReviewRows);
    Report->SetNumberField(TEXT("realCaseCount"), RealCaseCount);
    Report->SetNumberField(TEXT("reviewDiagnosticCaseCount"), ReviewRows.Num());
    Report->SetBoolField(TEXT("reviewDiagnosticsCountTowardPass"), false);
    Report->SetBoolField(TEXT("allRealCasesPassed"), AllRealCasesPassed);
    Report->SetBoolField(TEXT("preExistingProductionTabPreserved"), bExistingTabPreserved);
    Report->SetBoolField(TEXT("ownedTabCloseAccepted"), bTabCloseAccepted);
    Report->SetBoolField(TEXT("ownedTabClosed"), bTabClosed);
    Report->SetBoolField(TEXT("productServiceStateRestored"), bProductStateRestored);
    Report->SetStringField(TEXT("moduleFilename"), FModuleManager::Get().GetModuleFilename(TEXT("NodeForgeEditor")));
    Report->SetStringField(TEXT("moduleFileSha256"),
        NodeForgePrototype::FileSha256(FModuleManager::Get().GetModuleFilename(TEXT("NodeForgeEditor"))));
    Report->SetNumberField(TEXT("pid"), FPlatformProcess::GetCurrentProcessId());
    Report->SetStringField(TEXT("scope"),
        TEXT("Actual native Slate rendering in a real SDockTab and fixed review SWindow. The real host is the formal NodeForgePanel::Create factory; panel dimensions are calibrated to the requested local sizes, and pass requires layout plus render geometry stable after animation time advances. Review results are diagnostic evidence only. No mouse click, import/file dialog/clipboard or human approval is implied."));
    return NodeForgePrototype::WriteJson(Report, Output) && !HasAnyErrors();
}
#endif
