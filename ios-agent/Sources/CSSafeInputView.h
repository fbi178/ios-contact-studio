//
//  CSSafeInputView.h
//  自定义键盘 —— 绕开系统键盘的 CoreImage 崩溃
//
//  背景：iPhone10,3 / iOS 16.7.15 上，点输入框弹出系统键盘时，
//  候选栏按钮 TUICandidateArrowButton 会走
//      CUIShapeEffectStack → CIContext → CI::GLContext
//  创建 OpenGL ES 上下文（iOS 16 已废弃该 API），在 A11 上直接
//  EXC_BAD_ACCESS / SIGSEGV。7 次崩溃日志栈完全一致。
//
//  解法：给 UITextField 设置 inputView 为本类实例，系统就不再加载
//  UIKeyboard，也就不会走到崩溃路径。功能等价。
//
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

typedef NS_ENUM(NSInteger, CSSafeInputMode) {
    CSSafeInputModeAlpha = 0,   // A-Z + 0-9 + 符号
    CSSafeInputModeNumeric = 1, // 0-9
};

@class CSSafeInputView;

@protocol CSSafeInputViewDelegate <NSObject>
/// 用户按下一个字符
- (void)safeInputView:(CSSafeInputView *)view didInputText:(NSString *)text;
/// 用户按删除
- (void)safeInputViewDidDelete:(CSSafeInputView *)view;
/// 用户按完成
- (void)safeInputViewDidFinish:(CSSafeInputView *)view;
@end

@interface CSSafeInputView : UIView

- (instancetype)initWithMode:(CSSafeInputMode)mode;
@property (nonatomic, weak, nullable) id<CSSafeInputViewDelegate> delegate;
@property (nonatomic, assign) CSSafeInputMode mode;

/// 便捷：把一个 UITextField 的输入源换成本键盘
/// （自动设置 inputView 与 inputAccessoryView，并接管代理）
+ (instancetype)attachToTextField:(UITextField *)field
                             mode:(CSSafeInputMode)mode
                         delegate:(id<CSSafeInputViewDelegate>)delegate;

@end

NS_ASSUME_NONNULL_END
