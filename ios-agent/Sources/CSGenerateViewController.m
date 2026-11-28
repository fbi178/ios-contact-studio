//
//  CSGenerateViewController.m
//  设备端生成界面
//
//  设计：不追求 PC 端的全量功能，只保证「掏出来就能用」：
//    · 地区用分段选择器（常用 8 个 + 全部可选）
//    · 数量用滑块 + 步进
//    · 一键生成并写入，结果显示在下方
//
#import "CSGenerateViewController.h"
#import "CSContactGenerator.h"
#import "CSSegmentDB.h"
#import "CSAddressBook.h"
#import "CSHTTPServer.h"

@interface CSGenerateViewController () <UIPickerViewDataSource, UIPickerViewDelegate>

@property (nonatomic, strong) UIScrollView *scroll;
@property (nonatomic, strong) UILabel *statLabel;
@property (nonatomic, strong) UIPickerView *regionPicker;
@property (nonatomic, strong) NSArray<NSString *> *regions;
@property (nonatomic, strong) UITextField *countField;
@property (nonatomic, strong) UISlider *countSlider;
@property (nonatomic, strong) UISwitch *emailSwitch;
@property (nonatomic, strong) UISwitch *companySwitch;
@property (nonatomic, strong) UISwitch *dedupeSwitch;
@property (nonatomic, strong) UIButton *genButton;
@property (nonatomic, strong) UITextView *resultView;
@property (nonatomic, strong) UIActivityIndicatorView *spinner;
@end

@implementation CSGenerateViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"生成通讯录";
    self.view.backgroundColor = [UIColor systemBackgroundColor];

    self.regions = [[CSSegmentDB shared] allRegions];
    if (!self.regions.count) self.regions = @[@"CN"];

    [self buildUI];
    [self refreshStats];
}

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

    // ---- 地区 ----
    UILabel *l1 = [self label:@"国家/地区" y:y];
    y += 26;

    self.regionPicker = [[UIPickerView alloc] initWithFrame:CGRectMake(pad, y, cw, 150)];
    self.regionPicker.dataSource = self;
    self.regionPicker.delegate = self;
    self.regionPicker.backgroundColor = [UIColor secondarySystemBackgroundColor];
    self.regionPicker.layer.cornerRadius = 10;
    [self.scroll addSubview:self.regionPicker];
    y += 158;

    UIButton *quick = [self button:@"跳到常用（CN）" y:y color:[UIColor systemBlueColor]];
    quick.frame = CGRectMake(pad, y, cw, 34);
    [quick addTarget:self action:@selector(jumpToCommon) forControlEvents:UIControlEventTouchUpInside];
    [self.scroll addSubview:quick];
    y += 42;

    // ---- 数量 ----
    UILabel *l2 = [self label:@"生成数量" y:y];
    y += 26;

    self.countField = [[UITextField alloc] initWithFrame:CGRectMake(pad, y, 100, 34)];
    self.countField.borderStyle = UITextFieldBorderStyleRoundedRect;
    self.countField.keyboardType = UIKeyboardTypeNumberPad;
    self.countField.text = @"100";
    self.countField.textAlignment = NSTextAlignmentCenter;
    self.countField.font = [UIFont monospacedDigitSystemFontOfSize:16 weight:UIFontWeightMedium];
    [self.countField addTarget:self action:@selector(countChanged)
             forControlEvents:UIControlEventEditingChanged];
    [self.scroll addSubview:self.countField];

    self.countSlider = [[UISlider alloc] initWithFrame:CGRectMake(pad + 110, y, cw - 110, 34)];
    self.countSlider.minimumValue = 1;
    self.countSlider.maximumValue = 2000;
    self.countSlider.value = 100;
    [self.countSlider addTarget:self action:@selector(sliderChanged)
              forControlEvents:UIControlEventValueChanged];
    [self.scroll addSubview:self.countSlider];
    y += 42;

    // ---- 开关 ----
    self.emailSwitch = [self switchRow:@"生成邮箱" y:&y pad:pad width:cw on:YES];
    self.companySwitch = [self switchRow:@"生成公司" y:&y pad:pad width:cw on:YES];
    self.dedupeSwitch = [self switchRow:@"跳过重复号码" y:&y pad:pad width:cw on:YES];

    y += 6;

    // ---- 生成按钮 ----
    self.genButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.genButton.frame = CGRectMake(pad, y, cw, 46);
    [self.genButton setTitle:@"生成并导入通讯录" forState:UIControlStateNormal];
    self.genButton.titleLabel.font = [UIFont boldSystemFontOfSize:16];
    self.genButton.backgroundColor = [UIColor systemBlueColor];
    [self.genButton setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
    self.genButton.layer.cornerRadius = 10;
    [self.genButton addTarget:self action:@selector(doGenerate)
             forControlEvents:UIControlEventTouchUpInside];
    [self.scroll addSubview:self.genButton];

    self.spinner = [[UIActivityIndicatorView alloc]
                    initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleMedium];
    self.spinner.frame = CGRectMake(w - pad - 34, y + 6, 34, 34);
    self.spinner.hidesWhenStopped = YES;
    [self.scroll addSubview:self.spinner];
    y += 56;

    // ---- 结果 ----
    self.resultView = [[UITextView alloc] initWithFrame:CGRectMake(pad, y, cw, 200)];
    self.resultView.editable = NO;
    self.resultView.font = [UIFont monospacedSystemFontOfSize:11 weight:UIFontWeightRegular];
    self.resultView.backgroundColor = [UIColor secondarySystemBackgroundColor];
    self.resultView.layer.cornerRadius = 10;
    self.resultView.text = @"点击上方按钮开始生成。\n\n所有数据在本机生成，不联网。";
    [self.scroll addSubview:self.resultView];
    y += 210;

    self.scroll.contentSize = CGSizeMake(w, y + 40);
}

- (UILabel *)label:(NSString *)text y:(CGFloat)y {
    UILabel *l = [[UILabel alloc] initWithFrame:CGRectMake(18, y, 240, 22)];
    l.text = text;
    l.font = [UIFont boldSystemFontOfSize:13];
    [self.scroll addSubview:l];
    return l;
}

- (UIButton *)button:(NSString *)title y:(CGFloat)y color:(UIColor *)color {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeSystem];
    [b setTitle:title forState:UIControlStateNormal];
    b.titleLabel.font = [UIFont systemFontOfSize:13];
    b.backgroundColor = [UIColor secondarySystemBackgroundColor];
    b.layer.cornerRadius = 8;
    return b;
}

- (UISwitch *)switchRow:(NSString *)title y:(CGFloat *)y pad:(CGFloat)pad
                  width:(CGFloat)w on:(BOOL)on {
    UILabel *l = [[UILabel alloc] initWithFrame:CGRectMake(pad, *y + 4, w - 70, 28)];
    l.text = title;
    l.font = [UIFont systemFontOfSize:14];
    [self.scroll addSubview:l];

    UISwitch *s = [[UISwitch alloc] initWithFrame:CGRectMake(pad + w - 60, *y, 60, 30)];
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
    v = MAX(1, MIN(v, 2000));
    self.countSlider.value = (float)v;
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

#pragma mark - 生成

- (void)doGenerate {
    NSString *region = [self selectedRegion];
    NSInteger count = MAX(1, MIN([self.countField.text integerValue], 2000));

    self.genButton.enabled = NO;
    [self.spinner startAnimating];
    self.resultView.text = [NSString stringWithFormat:
        @"正在生成 %ld 条 %@ 联系人…\n（首次会加载号段库）", (long)count, region];

    // 后台执行，避免阻塞主线程导致界面假死
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        NSDate *t0 = [NSDate date];

        CSGenOptions *o = [[CSGenOptions alloc] init];
        o.regions = @[region];
        o.count = count;
        o.perRegion = NO;
        o.withEmail = self.emailSwitch.on;
        o.withCompany = self.companySwitch.on;
        o.withNote = YES;
        o.noteText = @"设备端生成";

        NSArray<CSGenContact *> *list = [[CSContactGenerator shared] generate:o];
        NSTimeInterval genSecs = -[t0 timeIntervalSinceNow];

        if (list.count == 0) {
            dispatch_async(dispatch_get_main_queue(), ^{
                [self finishWithText:@"生成失败：号段库或姓名库未加载。\n"
                                     @"请确认 Bundle 内含 segments.json 与 names.json。"];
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

        // 抽样展示
        NSMutableString *sample = [NSMutableString string];
        NSInteger show = MIN(6, (NSInteger)list.count);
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
            @"  生成耗时 %.2fs\n"
            @"  写入耗时 %.2fs\n\n"
            @"样例：\n%@",
            (unsigned long)list.count, (long)r.imported,
            (long)r.skippedDuplicate, (long)r.failed,
            (long)total, genSecs, writeSecs, sample];

        if (r.errors.count) {
            text = [text stringByAppendingFormat:@"\n错误：\n%@",
                    [r.errors componentsJoinedByString:@"\n"]];
        }

        [[CSHTTPServer shared] addLog:[NSString stringWithFormat:
            @"设备端生成：%@ %ld 条 -> 写入 %ld（生成 %.2fs 写入 %.2fs）",
            region, (long)count, (long)r.imported, genSecs, writeSecs]];

        dispatch_async(dispatch_get_main_queue(), ^{
            [self finishWithText:text];
        });
    });
}

- (void)finishWithText:(NSString *)text {
    [self.spinner stopAnimating];
    self.genButton.enabled = YES;
    self.resultView.text = text;
    [self refreshStats];
}

- (void)refreshStats {
    CSContactGenerator *g = [CSContactGenerator shared];
    CSSegmentDB *s = [CSSegmentDB shared];
    self.statLabel.text = [NSString stringWithFormat:
        @"号段库 %ld 国 · 姓名库 %ld 语种\n邮箱组合 %,ld · 公司组合 %,ld",
        (long)s.countryCount, (long)g.languageCount,
        (long)g.emailComboCount, (long)g.companyComboCount];
}

#pragma mark - Picker

- (NSInteger)numberOfComponentsInPickerView:(UIPickerView *)pickerView {
    return 1;
}

- (NSInteger)pickerView:(UIPickerView *)pickerView
numberOfRowsInComponent:(NSInteger)component {
    return (NSInteger)self.regions.count;
}

- (NSString *)pickerView:(UIPickerView *)pickerView
             titleForRow:(NSInteger)row forComponent:(NSInteger)component {
    NSString *r = self.regions[(NSUInteger)row];
    NSInteger cc = [[CSSegmentDB shared] countryCodeForRegion:r];
    return [NSString stringWithFormat:@"%@  (+%ld)", r, (long)cc];
}

@end
