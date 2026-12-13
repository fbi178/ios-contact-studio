//
//  CSSafeInputView.h
//  自定义输入面板 —— 彻底绕开系统键盘
//
//  背景：iPhone10,3 / iOS 16.7.15 上，只要 UITextField 成为第一响应者，
//  系统就会加载 UIKeyboard，其候选栏箭头按钮走
//      CUIShapeEffectStack → CIContext → CI::GLContext
//  创建已废弃的 OpenGL ES 上下文，在 A11 上直接 SIGSEGV。
//
//  实测：给 field 设 inputView 无效 —— becomeFirstResponder 仍会
//  触发 reloadInputViews → UIKeyboardImpl setDelegate:force:，
//  崩溃链照旧（崩溃日志 84 帧可证）。
//
//  最终方案：输入框 userInteractionEnabled = NO，永不成为第一响应者；
//  点击时弹出本面板，由面板直接改写 field.text。系统键盘零加载。
//
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

typedef NS_ENUM(NSInteger, CSSafeInputMode) {
    CSSafeInputModeAlpha = 0,   // 字母 + 数字 + 符号
    CSSafeInputModeNumeric = 1, // 纯数字
};

@class CSSafeInputView;

@protocol CSSafeInputViewDelegate <NSObject>
- (void)safeInputView:(CSSafeInputView *)view didInputText:(NSString *)text;
- (void)safeInputViewDidDelete:(CSSafeInputView *)view;
/// 面板收起（点完成 / 点遮罩）
- (void)safeInputViewDidFinish:(CSSafeInputView *)view;
@end

@interface CSSafeInputView : UIView

- (instancetype)initWithMode:(CSSafeInputMode)mode;

@property (nonatomic, weak, nullable) id<CSSafeInputViewDelegate> delegate;
@property (nonatomic, assign) CSSafeInputMode mode;

/// 把输入框改成「只读 + 点击弹面板」模式。
/// 返回值交给调用方保存，点击输入框时调 presentInView: 弹出。
+ (instancetype)attachToTextField:(UITextField *)field
                             mode:(CSSafeInputMode)mode
                         delegate:(id<CSSafeInputViewDelegate>)delegate;

/// 从底部弹出面板
- (void)presentInView:(UIView *)host;

/// 收起面板
- (void)dismiss;

@end

NS_ASSUME_NONNULL_END
