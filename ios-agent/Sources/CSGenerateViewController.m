//
//  CSGenerateViewController.m
//  设备端生成界面
//
//  v1.2 更新：
//    · 国家名双语显示（中文/代码）
//    · 一键生成热门 20 国
//    · 立体按钮（多层阴影 + 按下位移）
//    · 与 PC 端一致的数量均分逻辑
//
#import "CSGenerateViewController.h"
#import "CSContactGenerator.h"
#import "CSSegmentDB.h"
#import "CSAddressBook.h"
#import "CSHTTPServer.h"
#import "CSVersion.h"
#import "CSSafeInputView.h"

@interface CSGenerateViewController () <UIPickerViewDataSource, UIPickerViewDelegate,
                                        UITextFieldDelegate,
                                        CSSafeInputViewDelegate>

@property (nonatomic, strong) UIScrollView *scroll;
@property (nonatomic, strong) UILabel *statLabel;
@property (nonatomic, strong) UILabel *versionLabel;
// 搜索框：不用 UISearchBar —— 它内部会强制弹出系统键盘，
// 在 iPhone10,3 / iOS 16.7.15 上会崩（CoreImage GLContext）。
@property (nonatomic, strong) UITextField *searchField;
@property (nonatomic, strong) CSSafeInputView *searchInput;
@property (nonatomic, strong) UIButton *searchClearBtn;
@property (nonatomic, strong) UIPickerView *regionPicker;
@property (nonatomic, strong) NSArray<NSString *> *allRegions;   // 全部
@property (nonatomic, strong) NSArray<NSString *> *regions;      // 过滤后
@property (nonatomic, strong) NSDictionary<NSString *, NSString *> *regionNames;
@property (nonatomic, strong) NSDictionary<NSString *, NSString *> *regionNamesEn;
@property (nonatomic, strong) NSArray<NSString *> *hotRegions;
@property (nonatomic, strong) UITextField *countField;
@property (nonatomic, strong) CSSafeInputView *countInput;
@property (nonatomic, strong) UISlider *countSlider;
@property (nonatomic, strong) UISwitch *emailSwitch;
@property (nonatomic, strong) UISwitch *companySwitch;
@property (nonatomic, strong) UISwitch *dedupeSwitch;
@property (nonatomic, strong) UIButton *genButton;
@property (nonatomic, strong) UIButton *hotButton;
@property (nonatomic, strong) UITextView *resultView;
@property (nonatomic, strong) UIActivityIndicatorView *spinner;
@end

@implementation CSGenerateViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"生成通讯录";
    self.view.backgroundColor = [UIColor systemBackgroundColor];

    [self loadRegionData];
    [self buildUI];
    [self refreshStats];
}

/// 加载地区列表、中英文名、热门列表
- (void)loadRegionData {
    CSSegmentDB *seg = [CSSegmentDB shared];
    if (!seg.loaded) [seg load];

    self.allRegions = [seg allRegions];
    if (!self.allRegions.count) self.allRegions = @[@"CN"];
    self.regions = self.allRegions;

    self.regionNames = [seg countryNames] ?: @{};
    self.regionNamesEn = [seg countryNamesEn] ?: @{};

    self.hotRegions = [seg hotRegions];
    if (!self.hotRegions.count) {
        self.hotRegions = @[@"CN", @"US", @"GB", @"JP", @"KR", @"DE", @"FR",
                            @"AU", @"CA", @"IN", @"BR", @"RU", @"SG", @"MY",
                            @"TH", @"VN", @"ID", @"AE", @"IT", @"ES"];
    }
}

#pragma mark - UI

- (void)buildUI {
    CGFloat w = self.view.bounds.size.width;
    CGFloat pad = 18;
    CGFloat y = 12;

    self.scroll = [[UIScrollView alloc] initWithFrame:self.view.bounds];
    self.scroll.autoresizingMask = UIViewAutoresizingFlexibleWidth |
                                   UIViewAutoresizingFlexibleHeight;
    [self.view addSubview:self.scroll];

    CGFloat cw = w - pad * 2;

    // ---- 库状态 ----
    self.statLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 38)];
    self.statLabel.numberOfLines = 2;
    self.statLabel.font = [UIFont systemFontOfSize:11];
    self.statLabel.textColor = [UIColor secondaryLabelColor];
    [self.scroll addSubview:self.statLabel];
    y += 44;

    // ---- 版本号 ----
    self.versionLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 16)];
    self.versionLabel.text = [NSString stringWithFormat:@"%@ · 构建于 %@",
                              CSAppVersionFull, @(__DATE__)];
    self.versionLabel.font = [UIFont monospacedSystemFontOfSize:9
                                                         weight:UIFontWeightRegular];
    self.versionLabel.textColor = [UIColor tertiaryLabelColor];
    self.versionLabel.textAlignment = NSTextAlignmentRight;
    [self.scroll addSubview:self.versionLabel];
    y += 20;

    // ---- 一键热门（放在最显眼位置）----
    self.hotButton = [self makeRaisedButton:@"🔥 一键生成热门 20 国"
                                     y:y width:cw pad:pad
                                   color:[UIColor colorWithRed:0.98 green:0.45
                                                          blue:0.09 alpha:1.0]];
    [self.hotButton addTarget:self action:@selector(doHotGenerate)
             forControlEvents:UIControlEventTouchUpInside];

    UILabel *hotHint = [[UILabel alloc] initWithFrame:CGRectMake(pad, y + 56, cw, 18)];
    hotHint.text = @"数量自动均分到每个国家/地区";
    hotHint.font = [UIFont systemFontOfSize:10.5];
    hotHint.textColor = [UIColor tertiaryLabelColor];
    [self.scroll addSubview:hotHint];
    y += 82;

    // ---- 搜索 ----
    [self addLabel:@"搜索国家/地区" y:y];
    y += 24;

    // 用 UITextField + 自定义键盘，不用 UISearchBar。
    // 系统键盘在 iPhone10,3 / iOS 16.7.15 上必崩（见 CSSafeInputView.h 注释）。
    UIView *searchBox = [[UIView alloc] initWithFrame:CGRectMake(pad, y, cw, 42)];
    searchBox.backgroundColor = [UIColor secondarySystemBackgroundColor];
    searchBox.layer.cornerRadius = 10;
    [self.scroll addSubview:searchBox];

    CGFloat clearW = 34;
    self.searchField = [[UITextField alloc] initWithFrame:
        CGRectMake(12, 0, cw - clearW - 16, 42)];
    self.searchField.placeholder = @"中文 / 英文 / 代码 / 区号，如 中国、Japan、JP、+81";
    self.searchField.font = [UIFont systemFontOfSize:14];
    self.searchField.autocorrectionType = UITextAutocorrectionTypeNo;
    self.searchField.autocapitalizationType = UITextAutocapitalizationTypeNone;
    self.searchField.clearButtonMode = UITextFieldViewModeNever;
    // 不设 delegate —— 输入框不参与系统文本交互
    [searchBox addSubview:self.searchField];

    // 输入框设为不可交互，点击时由 searchBox 的 tap 手势弹出面板。
    // 这样 UITextField 永不 becomeFirstResponder，系统键盘零加载。
    self.searchInput = [CSSafeInputView attachToTextField:self.searchField
                                                     mode:CSSafeInputModeAlpha
                                                 delegate:self];
    self.searchField.userInteractionEnabled = NO;

    UITapGestureRecognizer *searchTap =
        [[UITapGestureRecognizer alloc] initWithTarget:self
                                                action:@selector(openSearchInput)];
    [searchBox addGestureRecognizer:searchTap];

    self.searchClearBtn = [UIButton buttonWithType:UIButtonTypeSystem];
    self.searchClearBtn.frame = CGRectMake(cw - clearW - 4, 4, clearW, 34);
    [self.searchClearBtn setTitle:@"✕" forState:UIControlStateNormal];
    self.searchClearBtn.titleLabel.font = [UIFont systemFontOfSize:15];
    self.searchClearBtn.tintColor = [UIColor secondaryLabelColor];
    [self.searchClearBtn addTarget:self action:@selector(clearSearch)
                  forControlEvents:UIControlEventTouchUpInside];
    [searchBox addSubview:self.searchClearBtn];
    y += 50;

    // ---- 地区 ----
    [self addLabel:@"国家/地区" y:y];
    y += 26;

    self.regionPicker = [[UIPickerView alloc] initWithFrame:CGRectMake(pad, y, cw, 150)];
    self.regionPicker.dataSource = self;
    self.regionPicker.delegate = self;
    self.regionPicker.backgroundColor = [UIColor secondarySystemBackgroundColor];
    self.regionPicker.layer.cornerRadius = 10;
    [self.scroll addSubview:self.regionPicker];
    y += 158;

    UIButton *quick = [UIButton buttonWithType:UIButtonTypeSystem];
    quick.frame = CGRectMake(pad, y, cw, 34);
    [quick setTitle:@"跳到常用（CN 中国）" forState:UIControlStateNormal];
    quick.titleLabel.font = [UIFont systemFontOfSize:12.5];
    quick.backgroundColor = [UIColor tertiarySystemBackgroundColor];
    quick.layer.cornerRadius = 8;
    [quick addTarget:self action:@selector(jumpToCommon)
    forControlEvents:UIControlEventTouchUpInside];
    [self.scroll addSubview:quick];
    y += 42;

    // ---- 数量 ----
    [self addLabel:@"生成数量" y:y];
    y += 26;

    self.countField = [[UITextField alloc] initWithFrame:CGRectMake(pad, y, 100, 34)];
    self.countField.borderStyle = UITextBorderStyleRoundedRect;
    // 不用系统数字键盘：同样会走 CoreImage 崩溃路径
    self.countField.keyboardType = UIKeyboardTypeNumberPad;
    self.countField.text = @"100";
    self.countField.textAlignment = NSTextAlignmentCenter;
    self.countField.font = [UIFont monospacedDigitSystemFontOfSize:16
                                                            weight:UIFontWeightMedium];
    [self.scroll addSubview:self.countField];

    // 数量框同理：只读 + 点弹面板（文本变化由 syncFromField 处理）
    self.countInput = [CSSafeInputView attachToTextField:self.countField
                                                    mode:CSSafeInputModeNumeric
                                                delegate:self];
    self.countField.userInteractionEnabled = NO;
    UITapGestureRecognizer *countTap =
        [[UITapGestureRecognizer alloc] initWithTarget:self
                                                action:@selector(openCountInput)];
    [self.countField addGestureRecognizer:countTap];

    self.countSlider = [[UISlider alloc] initWithFrame:CGRectMake(pad + 110, y,
                                                                 cw - 110, 34)];
    self.countSlider.minimumValue = 1;
    self.countSlider.maximumValue = 2000;
    self.countSlider.value = 100;
    [self.countSlider addTarget:self action:@selector(sliderChanged)
               forControlEvents:UIControlEventValueChanged];
    [self.scroll addSubview:self.countSlider];
    y += 42;

    // ---- 开关 ----
    self.emailSwitch = [self addSwitch:@"生成邮箱" y:&y pad:pad width:cw on:YES];
    self.companySwitch = [self addSwitch:@"生成公司" y:&y pad:pad width:cw on:YES];
    self.dedupeSwitch = [self addSwitch:@"跳过重复号码" y:&y pad:pad width:cw on:YES];

    y += 8;

    // ---- 单国生成 ----
    self.genButton = [self makeRaisedButton:@"生成并导入通讯录"
                                       y:y width:cw pad:pad
                                     color:[UIColor colorWithRed:0.23 green:0.47
                                                            blue:0.91 alpha:1.0]];
    [self.genButton addTarget:self action:@selector(doGenerate)
             forControlEvents:UIControlEventTouchUpInside];
    y += 62;

    self.spinner = [[UIActivityIndicatorView alloc]
                    initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleMedium];
    self.spinner.frame = CGRectMake(w - pad - 32, y - 52, 32, 32);
    self.spinner.hidesWhenStopped = YES;
    [self.scroll addSubview:self.spinner];

    // ---- 结果 ----
    self.resultView = [[UITextView alloc] initWithFrame:CGRectMake(pad, y, cw, 220)];
    self.resultView.editable = NO;
    self.resultView.font = [UIFont monospacedSystemFontOfSize:11
                                                      weight:UIFontWeightRegular];
    self.resultView.backgroundColor = [UIColor secondarySystemBackgroundColor];
    self.resultView.layer.cornerRadius = 10;
    self.resultView.text = @"点击上方按钮开始生成。\n\n所有数据在本机生成，不联网。";
    [self.scroll addSubview:self.resultView];
    y += 232;

    self.scroll.contentSize = CGSizeMake(w, y + 30);
}

#pragma mark - 立体按钮

/// 用多层阴影做出凸起效果，与 PC 端视觉一致
- (UIButton *)makeRaisedButton:(NSString *)title y:(CGFloat)y
                         width:(CGFloat)w pad:(CGFloat)pad color:(UIColor *)color {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
    b.frame = CGRectMake(pad, y, w, 50);
    [b setTitle:title forState:UIControlStateNormal];
    [b setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    b.titleLabel.font = [UIFont boldSystemFontOfSize:15];

    // 渐变背景
    CAGradientLayer *g = [CAGradientLayer layer];
    g.frame = b.bounds;
    g.colors = @[(id)[self lighten:color amount:0.18].CGColor,
                 (id)color.CGColor,
                 (id)[self darken:color amount:0.12].CGColor];
    g.locations = @[@0.0, @0.55, @1.0];
    g.cornerRadius = 11;
    [b.layer insertSublayer:g atIndex:0];

    b.layer.cornerRadius = 11;
    // 立体感：底部厚阴影 + 外投影
    b.layer.shadowColor = [self darken:color amount:0.35].CGColor;
    b.layer.shadowOffset = CGSizeMake(0, 4);
    b.layer.shadowRadius = 0;
    b.layer.shadowOpacity = 1.0;
    b.layer.masksToBounds = NO;

    // 顶部高光
    CAGradientLayer *gloss = [CAGradientLayer layer];
    gloss.frame = CGRectMake(0, 0, w, 25);
    gloss.colors = @[(id)[UIColor colorWithWhite:1.0 alpha:0.28].CGColor,
                     (id)[UIColor colorWithWhite:1.0 alpha:0.02].CGColor];
    gloss.cornerRadius = 11;
    [b.layer insertSublayer:gloss above:g];

    [b addTarget:self action:@selector(buttonTouchDown:)
forControlEvents:UIControlEventTouchDown];
    [b addTarget:self action:@selector(buttonTouchUp:)
forControlEvents:UIControlEventTouchUpInside | UIControlEventTouchUpOutside |
                 UIControlEventTouchCancel];
    [self.scroll addSubview:b];
    return b;
}

- (void)buttonTouchDown:(UIButton *)b {
    [UIView animateWithDuration:0.08 animations:^{
        b.transform = CGAffineTransformMakeTranslation(0, 4);
        b.layer.shadowOffset = CGSizeMake(0, 0);
        b.alpha = 0.92;
    }];
}

- (void)buttonTouchUp:(UIButton *)b {
    [UIView animateWithDuration:0.12 animations:^{
        b.transform = CGAffineTransformIdentity;
        b.layer.shadowOffset = CGSizeMake(0, 4);
        b.alpha = 1.0;
    }];
}

- (UIColor *)lighten:(UIColor *)c amount:(CGFloat)a {
    CGFloat r, g, b, al;
    [c getRed:&r green:&g blue:&b alpha:&al];
    return [UIColor colorWithRed:MIN(1, r + a) green:MIN(1, g + a)
                            blue:MIN(1, b + a) alpha:al];
}

- (UIColor *)darken:(UIColor *)c amount:(CGFloat)a {
    CGFloat r, g, b, al;
    [c getRed:&r green:&g blue:&b alpha:&al];
    return [UIColor colorWithRed:MAX(0, r - a) green:MAX(0, g - a)
                            blue:MAX(0, b - a) alpha:al];
}

#pragma mark - 小部件

- (void)addLabel:(NSString *)text y:(CGFloat)y {
    UILabel *l = [[UILabel alloc] initWithFrame:CGRectMake(18, y, 240, 22)];
    l.text = text;
    l.font = [UIFont boldSystemFontOfSize:13];
    [self.scroll addSubview:l];
}

- (UISwitch *)addSwitch:(NSString *)title y:(CGFloat *)y pad:(CGFloat)pad
                  width:(CGFloat)w on:(BOOL)on {
    UILabel *l = [[UILabel alloc] initWithFrame:CGRectMake(pad, *y + 4, w - 70, 28)];
    l.text = title;
    l.font = [UIFont systemFontOfSize:14];
    [self.scroll addSubview:l];

    UISwitch *s = [[UISwitch alloc] initWithFrame:CGRectMake(pad + w - 55, *y, 55, 30)];
    s.on = on;
    [self.scroll addSubview:s];
    *y += 42;
    return s;
}

#pragma mark - 交互

- (void)jumpToCommon {
    NSUInteger idx = [self.regions indexOfObject:@"CN"];
    if (idx != NSNotFound) {
        [self.regionPicker selectRow:(NSInteger)idx inComponent:0 animated:YES];
    }
}

- (void)countChanged {
    NSInteger v = [self.countField.text integerValue];
    self.countSlider.value = (float)MAX(1, MIN(v, 2000));
}

- (void)sliderChanged {
    self.countField.text = [NSString stringWithFormat:@"%ld",
                            (long)lroundf(self.countSlider.value)];
}

- (NSString *)selectedRegion {
    NSInteger row = [self.regionPicker selectedRowInComponent:0];
    if (row < 0 || row >= (NSInteger)self.regions.count) return @"CN";
    return self.regions[(NSUInteger)row];
}

#pragma mark - 生成核心

/// 统一的生成 + 写入流程
- (void)runGenerateWithRegions:(NSArray<NSString *> *)regions
                         count:(NSInteger)count
                     perRegion:(BOOL)perRegion
                         label:(NSString *)label {
    self.genButton.enabled = NO;
    self.hotButton.enabled = NO;
    [self.spinner startAnimating];
    self.resultView.text = [NSString stringWithFormat:
        @"正在生成 %ld 条（%@）…", (long)count, label];

    // 后台执行，避免阻塞主线程
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        NSDate *t0 = [NSDate date];

        CSGenOptions *o = [[CSGenOptions alloc] init];
        o.regions = regions;
        o.count = count;
        o.perRegion = perRegion;
        o.withEmail = self.emailSwitch.on;
        o.withCompany = self.companySwitch.on;
        o.withNote = YES;
        o.noteText = @"设备端生成";

        NSArray<CSGenContact *> *list = [[CSContactGenerator shared] generate:o];
        NSTimeInterval genSecs = -[t0 timeIntervalSinceNow];

        if (list.count == 0) {
            dispatch_async(dispatch_get_main_queue(), ^{
                [self finishWithText:
                    @"生成失败：号段库或姓名库未加载。\n"
                     "请确认 Bundle 内含 segments.json 与 names.json。"];
            });
            return;
        }

        NSMutableArray *payload = [NSMutableArray arrayWithCapacity:list.count];
        for (CSGenContact *c in list) {
            [payload addObject:@{
                @"first": c.firstName ?: @"",
                @"last": c.lastName ?: @"",
                @"display": c.displayName ?: @"",
                @"phone": c.e164 ?: @"",
                @"phone_alt": @"",
                @"email": c.email ?: @"",
                @"company": c.company ?: @"",
                @"title": c.title ?: @"",
                @"note": c.note ?: @"",
            }];
        }

        NSDate *t1 = [NSDate date];
        CSImportResult *r = [[CSAddressBook shared]
                             importContacts:payload skipDup:self.dedupeSwitch.on];
        NSTimeInterval writeSecs = -[t1 timeIntervalSinceNow];
        NSInteger total = [[CSAddressBook shared] countContacts];

        // 各国实际条数
        NSMutableDictionary *dist = [NSMutableDictionary dictionary];
        for (CSGenContact *c in list) {
            NSNumber *n = dist[c.region] ?: @0;
            dist[c.region] = @([n integerValue] + 1);
        }
        NSMutableString *distText = [NSMutableString string];
        NSArray *sortedR = [[dist allKeys] sortedArrayUsingSelector:@selector(compare:)];
        NSInteger shown = 0;
        for (NSString *r2 in sortedR) {
            if (shown >= 6) { [distText appendString:@" …"]; break; }
            [distText appendFormat:@"%@×%@ ", r2, dist[r2]];
            shown++;
        }

        NSMutableString *sample = [NSMutableString string];
        NSInteger show = MIN(5, (NSInteger)list.count);
        for (NSInteger i = 0; i < show; i++) {
            CSGenContact *c = list[(NSUInteger)i];
            [sample appendFormat:@"%@  %@\n", c.displayName, c.e164];
        }

        NSString *text = [NSString stringWithFormat:
            @"✓ 生成完成\n"
            @"  生成    %lu 条\n"
            @"  写入    %ld 条\n"
            @"  跳过    %ld 条\n"
            @"  失败    %ld 条\n"
            @"  通讯录  共 %ld 条\n\n"
            @"  覆盖    %lu 个国家/地区\n"
            @"  分布    %@\n"
            @"  生成耗时 %.2fs\n"
            @"  写入耗时 %.2fs\n\n"
            @"样例：\n%@",
            (unsigned long)list.count, (long)r.imported,
            (long)r.skippedDuplicate, (long)r.failed, (long)total,
            (unsigned long)sortedR.count, distText,
            genSecs, writeSecs, sample];

        if (r.errors.count) {
            text = [text stringByAppendingFormat:@"\n错误：\n%@",
                    [r.errors componentsJoinedByString:@"\n"]];
        }

        [[CSHTTPServer shared] addLog:[NSString stringWithFormat:
            @"设备端生成：%@ %ld 条 -> 写入 %ld（%.2fs + %.2fs）",
            label, (long)count, (long)r.imported, genSecs, writeSecs]];

        dispatch_async(dispatch_get_main_queue(), ^{
            [self finishWithText:text];
        });
    });
}

- (void)doGenerate {
    NSString *region = [self selectedRegion];
    NSInteger count = MAX(1, MIN([self.countField.text integerValue], 2000));
    NSString *cn = self.regionNames[region] ?: region;
    [self runGenerateWithRegions:@[region] count:count perRegion:NO
                          label:[NSString stringWithFormat:@"%@/%@", cn, region]];
}

- (void)doHotGenerate {
    NSInteger total = MAX(1, MIN([self.countField.text integerValue], 2000));
    // 与 PC 端一致：总数均分到 20 国，余数自动补给前面的国家
    [self runGenerateWithRegions:self.hotRegions count:total perRegion:NO
                          label:[NSString stringWithFormat:@"热门 %lu 国",
                                 (unsigned long)self.hotRegions.count]];
}

- (void)finishWithText:(NSString *)text {
    [self.spinner stopAnimating];
    self.genButton.enabled = YES;
    self.hotButton.enabled = YES;
    self.resultView.text = text;
    [self refreshStats];
}

- (void)refreshStats {
    [self updateRegionCountHint];
}

#pragma mark - 搜索过滤

- (void)clearSearch {
    self.searchField.text = @"";
    [self applyFilter:@""];
    // 输入框永不成为第一响应者，无需 resign
}

#pragma mark - 自定义输入面板

- (void)openSearchInput {
    [self.searchInput presentInView:self.navigationController.view ?: self.view];
}

- (void)openCountInput {
    [self.countInput presentInView:self.navigationController.view ?: self.view];
}

/// 面板归属：返回该面板正在编辑的输入框
- (UITextField *)fieldForPanel:(CSSafeInputView *)panel {
    if (panel == self.searchInput) return self.searchField;
    if (panel == self.countInput) return self.countField;
    return nil;
}

#pragma mark - CSSafeInputViewDelegate

- (void)safeInputView:(CSSafeInputView *)view didInputText:(NSString *)text {
    UITextField *tf = [self fieldForPanel:view];
    if (!tf) return;
    tf.text = [(tf.text ?: @"") stringByAppendingString:text];
    [self syncFromField:tf];
}

- (void)safeInputViewDidDelete:(CSSafeInputView *)view {
    UITextField *tf = [self fieldForPanel:view];
    if (!tf) return;
    NSString *t = tf.text ?: @"";
    if (t.length > 0) {
        tf.text = [t substringToIndex:t.length - 1];
        [self syncFromField:tf];
    }
}

- (void)safeInputViewDidFinish:(CSSafeInputView *)view {
    // 面板收起时把结果同步给业务逻辑
    UITextField *tf = [self fieldForPanel:view];
    if (tf) [self syncFromField:tf];
}

/// 输入框内容变化后同步到业务状态
- (void)syncFromField:(UITextField *)tf {
    if (tf == self.searchField) {
        [self applyFilter:tf.text ?: @""];
    } else if (tf == self.countField) {
        NSInteger v = [tf.text integerValue];
        v = MAX(1, MIN(v, 2000));
        self.countSlider.value = (float)v;
    }
}

/// 多字段匹配：中文名、英文名、地区码、国际区号
- (void)applyFilter:(NSString *)text {
    NSString *q = [text stringByTrimmingCharactersInSet:
                   [NSCharacterSet whitespaceCharacterSet]];
    if (q.length == 0) {
        self.regions = self.allRegions;
    } else {
        NSString *ql = [q lowercaseString];
        // 去掉前导 + 便于匹配区号
        NSString *qNum = [ql hasPrefix:@"+"] ? [ql substringFromIndex:1] : ql;

        NSMutableArray *hits = [NSMutableArray array];
        CSSegmentDB *seg = [CSSegmentDB shared];
        for (NSString *r in self.allRegions) {
            NSString *cn = self.regionNames[r] ?: @"";
            NSString *en = self.regionNamesEn[r] ?: @"";

            // 1. 中文名包含
            if (cn.length && [cn containsString:q]) {
                [hits addObject:r]; continue;
            }
            // 2. 英文名包含（忽略大小写）
            if (en.length && [[en lowercaseString] containsString:ql]) {
                [hits addObject:r]; continue;
            }
            // 3. 地区码完全匹配或前缀
            if ([[r lowercaseString] hasPrefix:ql]) {
                [hits addObject:r]; continue;
            }
            // 4. 国际区号匹配
            NSInteger cc = [seg countryCodeForRegion:r];
            NSString *ccs = [NSString stringWithFormat:@"%ld", (long)cc];
            if (qNum.length && [ccs hasPrefix:qNum]) {
                [hits addObject:r]; continue;
            }
        }
        self.regions = hits;
    }

    [self.regionPicker reloadAllComponents];
    if (self.regions.count) {
        [self.regionPicker selectRow:0 inComponent:0 animated:NO];
    }
    [self updateRegionCountHint];
}

- (void)updateRegionCountHint {
    NSUInteger total = self.allRegions.count;
    NSUInteger shown = self.regions.count;
    if (shown == total) {
        self.statLabel.text = [NSString stringWithFormat:
            @"号段库 %ld 国 · 姓名库 %ld 语种\n邮箱组合 %ld · 公司组合 %ld",
            (long)[CSSegmentDB shared].countryCount,
            (long)[CSContactGenerator shared].languageCount,
            (long)[CSContactGenerator shared].emailComboCount,
            (long)[CSContactGenerator shared].companyComboCount];
    } else {
        self.statLabel.text = [NSString stringWithFormat:
            @"筛选出 %lu / %lu 个国家/地区\n继续输入可缩小范围",
            (unsigned long)shown, (unsigned long)total];
    }
}

#pragma mark - Picker

- (NSInteger)numberOfComponentsInPickerView:(UIPickerView *)pickerView {
    return 1;
}

- (NSInteger)pickerView:(UIPickerView *)pickerView
numberOfRowsInComponent:(NSInteger)component {
    return (NSInteger)self.regions.count;
}

/// 双语显示：中文/代码
- (NSString *)pickerView:(UIPickerView *)pickerView
             titleForRow:(NSInteger)row forComponent:(NSInteger)component {
    NSString *r = self.regions[(NSUInteger)row];
    NSInteger cc = [[CSSegmentDB shared] countryCodeForRegion:r];
    NSString *cn = self.regionNames[r];
    if (cn.length) {
        return [NSString stringWithFormat:@"%@/%@  (+%ld)", cn, r, (long)cc];
    }
    return [NSString stringWithFormat:@"%@  (+%ld)", r, (long)cc];
}

/// 用自定义视图让文字更大更清楚
- (UIView *)pickerView:(UIPickerView *)pickerView
           viewForRow:(NSInteger)row forComponent:(NSInteger)component
          reusingView:(UIView *)view {
    UILabel *l = (UILabel *)view;
    if (!l) {
        l = [[UILabel alloc] initWithFrame:CGRectMake(0, 0, pickerView.bounds.size.width, 32)];
        l.textAlignment = NSTextAlignmentCenter;
        l.font = [UIFont systemFontOfSize:16 weight:UIFontWeightMedium];
    }
    NSString *r = self.regions[(NSUInteger)row];
    NSInteger cc = [[CSSegmentDB shared] countryCodeForRegion:r];
    NSString *cn = self.regionNames[r];
    l.text = cn.length
        ? [NSString stringWithFormat:@"%@/%@   +%ld", cn, r, (long)cc]
        : [NSString stringWithFormat:@"%@   +%ld", r, (long)cc];
    return l;
}

@end
