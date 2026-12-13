//
//  CSSafeInputView.m
//  自定义输入面板 —— 彻底绕开系统键盘
//
//  === 为什么不用 inputView ===
//  给 UITextField 设置 inputView 后，becomeFirstResponder 仍会走：
//      UIResponder becomeFirstResponder
//      → reloadInputViews
//      → UIKeyboardImpl setDelegate:force:fromBecomeFirstResponder
//      → UIKeyboardCandidateController loadCandidateBar
//      → TUICandidateArrowButton updateStyle
//      → CUIShapeEffectStack → CIContext → CI::GLContext
//      → EXC_BAD_ACCESS / SIGSEGV
//  实测崩溃日志（iPhone10,3 / iOS 16.7.15）证实这条链一直在。
//
//  === 现在的做法 ===
//  UITextField 永不成为第一响应者（userInteractionEnabled = NO）。
//  点击输入框时弹出一个自定义面板（本类），由它直接改 field.text。
//  这样 UIKeyboard 完全不会被加载，崩溃路径彻底切断。
//
#import "CSSafeInputView.h"

static const CGFloat kKeyH = 40.0;
static const CGFloat kKeyGap = 4.0;
static const CGFloat kPanelH = 260.0;

@interface CSSafeInputView ()
@property (nonatomic, strong) NSMutableArray<UIButton *> *keys;
@property (nonatomic, weak) UITextField *boundField;
@property (nonatomic, assign) BOOL shiftOn;
@property (nonatomic, strong) UIView *panel;
@property (nonatomic, strong) UILabel *previewLabel;
@property (nonatomic, strong) UIView *dimView;
@end

@implementation CSSafeInputView

- (instancetype)initWithMode:(CSSafeInputMode)mode {
    if (self = [super initWithFrame:CGRectMake(0, 0, [UIScreen mainScreen].bounds.size.width,
                                               kPanelH + 44)]) {
        _mode = mode;
        _keys = [NSMutableArray array];
        self.backgroundColor = [UIColor clearColor];
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth;
        [self buildUI];
    }
    return self;
}

#pragma mark - 面板

- (void)buildUI {
    CGFloat w = [UIScreen mainScreen].bounds.size.width;
    CGFloat totalH = kPanelH + 44;

    // 半透明遮罩：点空白处收起
    self.dimView = [[UIView alloc] initWithFrame:CGRectMake(0, 0, w, totalH)];
    self.dimView.backgroundColor = [UIColor colorWithWhite:0 alpha:0.35];
    UITapGestureRecognizer *tap =
        [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(dismiss)];
    [self.dimView addGestureRecognizer:tap];
    [self addSubview:self.dimView];

    // 面板本体
    self.panel = [[UIView alloc] initWithFrame:
        CGRectMake(0, 44, w, kPanelH)];
    self.panel.backgroundColor = [UIColor secondarySystemBackgroundColor];
    self.panel.layer.cornerRadius = 14;
    self.panel.layer.maskedCorners = kCALayerMinXMinYCorner | kCALayerMaxXMinYCorner;
    [self addSubview:self.panel];

    // 顶部：预览 + 完成
    self.previewLabel = [[UILabel alloc] initWithFrame:CGRectMake(16, 8, w - 110, 28)];
    self.previewLabel.font = [UIFont monospacedSystemFontOfSize:15
                                                        weight:UIFontWeightMedium];
    self.previewLabel.textColor = [UIColor labelColor];
    self.previewLabel.text = @"";
    [self.panel addSubview:self.previewLabel];

    UIButton *done = [UIButton buttonWithType:UIButtonTypeSystem];
    done.frame = CGRectMake(w - 84, 6, 70, 32);
    [done setTitle:@"完成" forState:UIControlStateNormal];
    done.titleLabel.font = [UIFont boldSystemFontOfSize:15];
    done.backgroundColor = [UIColor systemBlueColor];
    [done setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    done.layer.cornerRadius = 8;
    [done addTarget:self action:@selector(dismiss) forControlEvents:UIControlEventTouchUpInside];
    [self.panel addSubview:done];

    [self buildKeys];
}

- (void)buildKeys {
    for (UIButton *b in self.keys) [b removeFromSuperview];
    [self.keys removeAllObjects];

    NSArray<NSArray<NSString *> *> *rows =
        self.mode == CSSafeInputModeNumeric
            ? @[@[@"1", @"2", @"3"],
                @[@"4", @"5", @"6"],
                @[@"7", @"8", @"9"],
                @[@"⌫", @"0", @"清空"]]
            : @[@[@"1", @"2", @"3", @"4", @"5", @"6", @"7", @"8", @"9", @"0"],
                @[@"q", @"w", @"e", @"r", @"t", @"y", @"u", @"i", @"o", @"p"],
                @[@"a", @"s", @"d", @"f", @"g", @"h", @"j", @"k", @"l", @"-", @"."],
                @[@"⇧", @"z", @"x", @"c", @"v", @"b", @"n", @"m", @"+", @"⌫"],
                @[@"空格", @"清空"]];

    CGFloat w = self.panel.bounds.size.width;
    CGFloat y = 42;

    for (NSArray<NSString *> *row in rows) {
        NSUInteger n = row.count;
        CGFloat kw = (w - kKeyGap * (n + 1)) / n;
        CGFloat x = kKeyGap;

        for (NSString *title in row) {
            UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];

            CGFloat thisW = kw;
            if ([title isEqualToString:@"空格"]) thisW = kw * 4 + kKeyGap * 3;
            if ([title isEqualToString:@"清空"]) thisW = kw * 2 + kKeyGap;

            b.frame = CGRectMake(x, y, thisW, kKeyH);
            x += thisW + kKeyGap;

            [b setTitle:title forState:UIControlStateNormal];
            [b setTitleColor:[UIColor labelColor] forState:UIControlStateNormal];
            b.titleLabel.font = [UIFont systemFontOfSize:17 weight:UIFontWeightMedium];

            // 立体键帽
            b.backgroundColor = [UIColor tertiarySystemBackgroundColor];
            b.layer.cornerRadius = 6;
            b.layer.shadowColor = [UIColor blackColor].CGColor;
            b.layer.shadowOffset = CGSizeMake(0, 1.5);
            b.layer.shadowRadius = 0;
            b.layer.shadowOpacity = 0.25;
            b.layer.masksToBounds = NO;

            [b addTarget:self action:@selector(keyDown:) forControlEvents:UIControlEventTouchDown];
            [b addTarget:self action:@selector(keyUp:)
        forControlEvents:UIControlEventTouchUpInside | UIControlEventTouchUpOutside |
                         UIControlEventTouchCancel];

            [self.panel addSubview:b];
            [self.keys addObject:b];
        }
        y += kKeyH + kKeyGap;
    }
}

- (void)setMode:(CSSafeInputMode)mode {
    if (_mode == mode) return;
    _mode = mode;
    [self buildKeys];
}

#pragma mark - 按键

- (void)keyDown:(UIButton *)b {
    b.backgroundColor = [UIColor systemGray4Color];
}

- (void)keyUp:(UIButton *)b {
    b.backgroundColor = [UIColor tertiarySystemBackgroundColor];
    NSString *t = [b titleForState:UIControlStateNormal];

    if ([t isEqualToString:@"⌫"]) {
        [self.delegate safeInputViewDidDelete:self];
        return;
    }
    if ([t isEqualToString:@"清空"]) {
        self.boundField.text = @"";
        [self refreshPreview];
        [self.delegate safeInputViewDidFinish:self];
        return;
    }
    if ([t isEqualToString:@"⇧"]) {
        self.shiftOn = !self.shiftOn;
        [self applyShift];
        return;
    }
    if ([t isEqualToString:@"空格"]) {
        [self.delegate safeInputView:self didInputText:@" "];
        return;
    }
    NSString *out = self.shiftOn ? [t uppercaseString] : t;
    [self.delegate safeInputView:self didInputText:out];
    if (self.shiftOn) {
        self.shiftOn = NO;
        [self applyShift];
    }
}

- (void)applyShift {
    for (UIButton *b in self.keys) {
        NSString *t = [b titleForState:UIControlStateNormal];
        if (t.length == 1 &&
            [t rangeOfCharacterFromSet:[NSCharacterSet letterCharacterSet]].location != NSNotFound) {
            [b setTitle:self.shiftOn ? [t uppercaseString] : [t lowercaseString]
               forState:UIControlStateNormal];
        }
    }
}

- (void)refreshPreview {
    self.previewLabel.text = self.boundField.text ?: @"";
}

#pragma mark - 显示 / 收起

- (void)presentInView:(UIView *)host {
    CGFloat w = host.bounds.size.width;
    CGFloat h = host.bounds.size.height;
    CGFloat totalH = kPanelH + 44;

    self.frame = CGRectMake(0, 0, w, h);
    self.dimView.frame = self.frame;
    self.panel.frame = CGRectMake(0, h - kPanelH, w, kPanelH);
    [self buildKeys];
    [self refreshPreview];

    [host addSubview:self];
    self.alpha = 0;
    self.panel.transform = CGAffineTransformMakeTranslation(0, kPanelH);
    [UIView animateWithDuration:0.22 animations:^{
        self.alpha = 1;
        self.panel.transform = CGAffineTransformIdentity;
    }];
}

- (void)dismiss {
    [UIView animateWithDuration:0.18 animations:^{
        self.alpha = 0;
        self.panel.transform = CGAffineTransformMakeTranslation(0, kPanelH);
    } completion:^(BOOL finished) {
        [self removeFromSuperview];
        [self.delegate safeInputViewDidFinish:self];
    }];
}

#pragma mark - 绑定

+ (instancetype)attachToTextField:(UITextField *)field
                             mode:(CSSafeInputMode)mode
                         delegate:(id<CSSafeInputViewDelegate>)delegate {
    CSSafeInputView *v = [[CSSafeInputView alloc] initWithMode:mode];
    v.delegate = delegate;
    v.boundField = field;

    // 关键：输入框本身不接受交互，永远不会成为第一响应者，
    // 系统键盘因此完全不会被加载。
    field.inputView = nil;
    field.inputAccessoryView = nil;
    field.delegate = nil;
    field.userInteractionEnabled = NO;
    field.tintColor = [UIColor clearColor];

    return v;
}

@end
