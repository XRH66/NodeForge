# BlueprintRules 分卷 4

[返回总页](BlueprintRules.md)

#### BuildString_Double

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"BuildString_Double"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `AppendTo`，category string，w
- 输入 `Prefix`，category string，w
- 输入 `InDouble`，category real / double，w，UE 默认文本 "0.0"
- 输入 `Suffix`，category string，w
- 输出 `ReturnValue`，category string

#### BuildString_Int

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"BuildString_Int"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `AppendTo`，category string，w
- 输入 `Prefix`，category string，w
- 输入 `InInt`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Suffix`，category string，w
- 输出 `ReturnValue`，category string

#### BuildString_Name

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"BuildString_Name"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `AppendTo`，category string，w
- 输入 `Prefix`，category string，w
- 输入 `InName`，category name，w，UE 默认文本 "None"，最长 1023
- 输入 `Suffix`，category string，w
- 输出 `ReturnValue`，category string

#### BuildString_Rotator

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"BuildString_Rotator"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `AppendTo`，category string，w
- 输入 `Prefix`，category string，w
- 输入 `InRot`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输入 `Suffix`，category string，w
- 输出 `ReturnValue`，category string

#### BuildString_Vector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"BuildString_Vector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `AppendTo`，category string，w
- 输入 `Prefix`，category string，w
- 输入 `InVector`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `Suffix`，category string，w
- 输出 `ReturnValue`，category string

#### Concat_StrStr

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Concat_StrStr"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `A`，category string，w
- 输入 `B`，category string，w
- 输出 `ReturnValue`，category string

#### Contains

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Contains"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SearchIn`，category string，w
- 输入 `Substring`，category string，w
- 输入 `bUseCase`，category bool，w，UE 默认文本 "false"
- 输入 `bSearchFromEnd`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### Conv_BoolToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_BoolToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InBool`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category string

#### Conv_DoubleToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_DoubleToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InDouble`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category string

#### Conv_IntToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_IntToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InInt`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### Conv_NameToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_NameToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InName`，category name，w，UE 默认文本 "None"，最长 1023
- 输出 `ReturnValue`，category string

#### Conv_RotatorToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_RotatorToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InRot`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category string

#### Conv_StringToDouble

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_StringToDouble"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Conv_StringToInt

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_StringToInt"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Conv_StringToName

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_StringToName"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `ReturnValue`，category name，UE 默认文本 "None"，最长 1023

#### Conv_StringToRotator

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_StringToRotator"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `OutConvertedRotator`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"
- 输出 `OutIsValid`，category bool，UE 默认文本 "false"

#### Conv_StringToVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_StringToVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `OutConvertedVector`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"
- 输出 `OutIsValid`，category bool，UE 默认文本 "false"

#### Conv_VectorToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Conv_VectorToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InVec`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category string

#### EqualEqual_StrStr

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"EqualEqual_StrStr"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `A`，category string，w
- 输入 `B`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### EqualEqual_StriStri

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"EqualEqual_StriStri"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `A`，category string，w
- 输入 `B`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### FindSubstring

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"FindSubstring"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SearchIn`，category string，w
- 输入 `Substring`，category string，w
- 输入 `bUseCase`，category bool，w，UE 默认文本 "false"
- 输入 `bSearchFromEnd`，category bool，w，UE 默认文本 "false"
- 输入 `StartPosition`，category int，w，UE 默认文本 "-1"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### GetCharacterAsNumber

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"GetCharacterAsNumber"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Index`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### GetSubstring

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"GetSubstring"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `StartIndex`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Length`，category int，w，UE 默认文本 "1"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### IsEmpty

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"IsEmpty"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InString`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### IsNumeric

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"IsNumeric"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### Left

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Left"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Count`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### LeftChop

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"LeftChop"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Count`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### LeftPad

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"LeftPad"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `ChCount`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### Len

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Len"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `S`，category string，w
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Mid

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Mid"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Start`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Count`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### NotEqual_StrStr

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"NotEqual_StrStr"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `A`，category string，w
- 输入 `B`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### NotEqual_StriStri

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"NotEqual_StriStri"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `A`，category string，w
- 输入 `B`，category string，w
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### Reverse

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Reverse"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category string

#### Right

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Right"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Count`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### RightChop

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"RightChop"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `Count`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### RightPad

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"RightPad"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输入 `ChCount`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category string

#### TimeSecondsToString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"TimeSecondsToString"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `InSeconds`，category real / float，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category string

#### ToLower

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"ToLower"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category string

#### ToUpper

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"ToUpper"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category string

#### Trim

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"Trim"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category string

#### TrimTrailing

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetStringLibrary","member":"TrimTrailing"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetStringLibrary，h，默认对象 /Script/Engine.Default__KismetStringLibrary
- 输入 `SourceString`，category string，w
- 输出 `ReturnValue`，category string

### owner /Script/Engine.KismetSystemLibrary（1）

#### PrintString

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetSystemLibrary","member":"PrintString"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.KismetSystemLibrary，h，默认对象 /Script/Engine.Default__KismetSystemLibrary
- 输入 `WorldContextObject`，category object，subtype /Script/CoreUObject.Object，h
- 输入 `InString`，category string，w，UE 默认文本 "Hello"
- 输入 `bPrintToScreen`，category bool，w，UE 默认文本 "true"
- 输入 `bPrintToLog`，category bool，w，UE 默认文本 "true"
- 输入 `TextColor`，category struct，subtype /Script/CoreUObject.LinearColor，UE 默认文本 "(R=0.000000,G=0.660000,B=1.000000,A=1.000000)"
- 输入 `Duration`，category real / float，w，UE 默认文本 "2.000000"
- 输入 `Key`，category name，w，UE 默认文本 "None"，最长 1023

### owner /Script/Engine.SceneComponent（6）

#### K2_GetComponentLocation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"K2_GetComponentLocation"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### K2_GetComponentRotation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"K2_GetComponentRotation"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"

#### K2_GetComponentScale

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"K2_GetComponentScale"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### K2_SetWorldLocation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"K2_SetWorldLocation"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输入 `NewLocation`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `bSweep`，category bool，w，UE 默认文本 "false"
- 输出 `SweepHitResult`，category struct，subtype /Script/Engine.HitResult
- 输入 `bTeleport`，category bool，w，UE 默认文本 "false"

#### K2_SetWorldRotation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"K2_SetWorldRotation"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输入 `NewRotation`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输入 `bSweep`，category bool，w，UE 默认文本 "false"
- 输出 `SweepHitResult`，category struct，subtype /Script/Engine.HitResult
- 输入 `bTeleport`，category bool，w，UE 默认文本 "false"

#### SetWorldScale3D

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.SceneComponent","member":"SetWorldScale3D"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.SceneComponent
- 输入 `NewScale`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"

