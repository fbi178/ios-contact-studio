//
//  CSSafeInputView.m
//  自定义键盘 —— 绕开系统键盘的 CoreImage 崩溃
//
#import "CSSafeInputView.h"

static const CGFloat kKeyH = 42.0;
static const CGFloat kKeyGap = 5.0;

@interface CSSafeInputView ()
@property (nonatomic, strong) NSMutableArray<UIButton *> *keys;
@property (nonatomic, weak) UITextField *boundField;
@property (nonatomic, assign) BOOL shiftOn;
@end

@implementation CSSafeInputView

- (instancetype)initWithMode:(CSSafeInputMode)mode {
    CGFloat h = [self heightForMode:mode];
    if (self = [super initWithFrame:CGRectMake(0, 0, [UIScreen mainScreen].bounds.size.width, h)]) {
        _mode = mode;
        _keys = [NSMutableArray array];
        self.backgroundColor = [UIColor secondarySystemBackgroundColor];
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth;
        [self buildKeys];
    }
    return self;
}

- (CGFloat)heightForMode:(CSSafeInputMode)mode {
    return mode == CSSafeInputModeNumeric ? 226 : 226;
}

- (void)setMode:(CSSafeInputMode)mode {
    if (_mode == mode) return;
    _mode = mode;
    for (UIButton *b in self.keys) [b removeFromSuperview];
    [self.keys removeAllObjects];
    [self buildKeys];
}

#pragma mark - 键位

- (void)buildKeys {
    NSArray<NSArray<NSString *> *> *rows =
        self.mode == CSSafeInputModeNumeric
            ? @[@[@"1", @"2", @"3"],
                @[@"4", @"5", @"6"],
                @[@"7", @"8", @"9"],
                @[@"⌫", @"0", @"✓"]]
            : @[@[@"1", @"2", @"3", @"4", @"5", @"6", @"7", @"8", @"9", @"0"],
                @[@"q", @"w", @"e", @"r", @"t", @"y", @"u", @"i", @"o", @"p"],
                @[@"a", @"s", @"d", @"f", @"g", @"h", @"j", @"k", @"l", @"-"],
                @[@"⇧", @"z", @"x", @"c", @"v", @"b", @"n", @"m", @".", @"⌫"],
                @[@"空格", @"✓"]];

    CGFloat w = self.bounds.size.width;
    CGFloat y = 6;
    BOOL shift = NO;
    self.shiftOn = NO;

    for (NSUInteger r = 0; r < rows.count; r++) {
        NSArray<NSString *> *row = rows[r];
        NSUInteger n = row.count;
        CGFloat totalGap = kKeyGap * (n + 1);
        CGFloat kw = (w - totalGap) / n;
        CGFloat x = kKeyGap;

        for (NSString *title in row) {
            UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];

            // 特殊键更宽
            CGFloat thisW = kw;
            if ([title isEqualToString:@"空格"]) thisW = kw * 4 + kKeyGap * 3;
            if ([title isEqualToString:@"✓"]) thisW = kw * 2 + kKeyGap;
            if ([title isEqualToString:@"⇧"]) thisW = kw * 1.5;

            b.frame = CGRectMake(x, y, thisW, kKeyH);
            x += thisW + kKeyGap;

            [b setTitle:title forState:UIControlStateNormal];
            [b setTitleColor:[UIColor labelColor] forState:UIControlStateNormal];
            b.titleLabel.font = [UIFont systemFontOfSize:17 weight:UIFontWeightMedium];

            // 立体键帽：浅色背景 + 底部厚边
            b.backgroundColor = [UIColor tertiarySystemBackgroundColor];
            b.layer.cornerRadius = 6;
            b.layer.shadowColor = [UIColor blackColor].CGColor;
            b.layer.shadowOffset = CGSizeMake(0, 1.5);
            b.layer.shadowRadius = 0;
            b.layer.shadowOpacity = 0.22;
            b.layer.masksToBounds = NO;

            [b addTarget:self action:@selector(keyTouchDown:)
        forControlEvents:UIControlEventTouchDown];
            [b addTarget:self action:@selector(keyTouchUp:)
        forControlEvents:UIControlEventTouchUpInside | UIControlEventTouchUpOutside |
                         UIControlEventTouchCancel];

            [self addSubview:b];
            [self.keys addObject:b];
        }
        y += kKeyH + kKeyGap;
    }
    self.shiftOn = shift;
}

- (void)keyTouchDown:(UIButton *)b {
    b.backgroundColor = [UIColor systemGray4Color];
}

- (void)keyTouchUp:(UIButton *)b {
    b.backgroundColor = [UIColor tertiarySystemBackgroundColor];
    NSString *t = [b titleForState:UIControlStateNormal];

    if ([t isEqualToString:@"⌫"]) {
        [self.delegate safeInputViewDidDelete:self];
        return;
    }
    if ([t isEqualToString:@"✓"]) {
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
        if (t.length == 1 && [t rangeOfCharacterFromSet:
                [NSCharacterSet letterCharacterSet]].location != NSNotFound) {
            [b setTitle:self.shiftOn ? [t uppercaseString] : [t lowercaseString]
               forState:UIControlStateNormal];
        }
    }
}

#pragma mark - 绑定

+ (instancetype)attachToTextField:(UITextField *)field
                             mode:(CSSafeInputMode)mode
                         delegate:(id<CSSafeInputViewDelegate>)delegate {
    CSSafeInputView *v = [[CSSafeInputView alloc] initWithMode:mode];
    v.delegate = delegate;
    v.boundField = field;

    // 关键：设置 inputView 后系统不再加载 UIKeyboard，
    // 从而避开 TUICandidateArrowButton → CIContext 的崩溃路径。
    field.inputView = v;
    field.inputAccessoryView = nil;
    field.delegate = nil;   // 由本键盘接管，不走系统文本代理

    // 光标仍然要显示
    field.tintColor = [UIColor systemBlueColor];
    return v;
}

@end
