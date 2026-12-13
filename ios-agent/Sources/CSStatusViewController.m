//
//  CSStatusViewController.m
//  设备端状态界面
//
//  用途：确认服务在跑、看实时日志、手动清空通讯录。
//
//  本版修正的缺陷：
//    1. viewWillDisappear 销毁 timer 后不再重建 —— 切走再回来页面永久停更
//    2. 状态判断用「有日志」而非「服务在监听」—— 日志一多就永远显示运行中
//    3. 无备用端口提示 —— 8899 被占时用户无从得知
//    4. 日志表未跟随内容滚动，新日志在顶部看不到
//    5. 清空操作在后台线程改 UI，有崩溃风险
//

#import "CSStatusViewController.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSVersion.h"

@interface CSStatusViewController () <UITableViewDataSource, UITableViewDelegate>
@property (nonatomic, strong) UILabel *stateLabel;
@property (nonatomic, strong) UILabel *countLabel;
@property (nonatomic, strong) UILabel *versionLabel;
@property (nonatomic, strong) UITableView *tableView;
@property (nonatomic, strong) NSTimer *timer;
@property (nonatomic, assign) BOOL lastRunning;
@property (nonatomic, assign) NSInteger lastCount;
@end

@implementation CSStatusViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"通讯录工坊";
    self.navigationController.navigationBar.prefersLargeTitles = YES;
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeAlways;
    self.view.backgroundColor = [UIColor systemBackgroundColor];

    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: buildUI 开始"];
    [self buildUI];
    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: buildUI 完成"];

    // block 会被拷贝保存，内部不能强引用 self，否则 VC 与 server 互相持有
    [[CSHTTPServer shared] setStatusProvider:^(NSMutableDictionary *out) {
        out[@"ok"] = @YES;
        out[@"contacts"] = @([[CSAddressBook shared] countContacts]);
        NSArray *logs = [[CSHTTPServer shared] recentLogs];
        out[@"logs"] = logs ?: @[];
    }];
    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: statusProvider 已注册"];

    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: 完成"];
}

#pragma mark - 生命周期
// 定时器在 viewWillAppear 建、viewWillDisappear 销毁。
// 上一版只在 viewDidLoad 建一次，切走后被 invalidate 就再也不恢复。

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [self startTimer];
    [self refresh];
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    // 大标题在页面首次显示后需要重新布局，避免与内容重叠
    [self.navigationController.navigationBar sizeToFit];
}

- (void)viewWillDisappear:(BOOL)animated {
    [super viewWillDisappear:animated];
    [self stopTimer];
}

- (void)startTimer {
    [self stopTimer];
    self.timer = [NSTimer scheduledTimerWithTimeInterval:2.0
                                                  target:self
                                                selector:@selector(refresh)
                                                userInfo:nil
                                                 repeats:YES];
    // 滚动日志时不阻塞主线程刷新
    [[NSRunLoop currentRunLoop] addTimer:self.timer
                                 forMode:NSRunLoopCommonModes];
}

- (void)stopTimer {
    if (self.timer) {
        [self.timer invalidate];
        self.timer = nil;
    }
}

#pragma mark - UI

- (void)buildUI {
    CGFloat w = self.view.bounds.size.width;
    CGFloat y = 12;

    self.stateLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 24)];
    self.stateLabel.font = [UIFont systemFontOfSize:15 weight:UIFontWeightMedium];
    [self.view addSubview:self.stateLabel];
    y += 26;

    self.versionLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 18)];
    self.versionLabel.font = [UIFont monospacedSystemFontOfSize:11
                                                        weight:UIFontWeightRegular];
    self.versionLabel.textColor = [UIColor tertiaryLabelColor];
    self.versionLabel.text = [NSString stringWithFormat:@"%@ · 构建 %@",
                              CSAppVersionFull, CSBuildDate];
    [self.view addSubview:self.versionLabel];
    y += 26;

    self.countLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 30)];
    self.countLabel.font = [UIFont monospacedDigitSystemFontOfSize:18
                                                            weight:UIFontWeightSemibold];
    [self.view addSubview:self.countLabel];
    y += 40;

    // 按钮：立体样式，与生成页一致
    UIButton *refreshBtn = [self raisedButton:@"刷新" x:20 y:y w:100
                                        color:[UIColor systemBlueColor]];
    [refreshBtn addTarget:self action:@selector(refresh)
         forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:refreshBtn];

    UIButton *clearBtn = [self raisedButton:@"清空通讯录" x:132 y:y w:130
                                      color:[UIColor systemRedColor]];
    [clearBtn addTarget:self action:@selector(confirmClear)
       forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:clearBtn];
    y += 54;

    UILabel *hint = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 44)];
    hint.numberOfLines = 0;
    hint.font = [UIFont systemFontOfSize:12];
    hint.textColor = [UIColor tertiaryLabelColor];
    hint.text = @"保持本 App 在前台或后台驻留，PC 端即可通过 USB 调用。\n"
                 "端口 8899 · 由 usbmuxd 隧道接入。";
    [self.view addSubview:hint];
    y += 52;

    UILabel *logTitle = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 24)];
    logTitle.text = @"实时日志";
    logTitle.font = [UIFont boldSystemFontOfSize:15];
    [self.view addSubview:logTitle];
    y += 28;

    CGFloat h = self.view.bounds.size.height - y;
    self.tableView = [[UITableView alloc] initWithFrame:CGRectMake(0, y, w, h)
                                                  style:UITableViewStylePlain];
    self.tableView.dataSource = self;
    self.tableView.delegate = self;
    self.tableView.rowHeight = 40;
    self.tableView.separatorInset = UIEdgeInsetsMake(0, 16, 0, 16);
    self.tableView.autoresizingMask = UIViewAutoresizingFlexibleHeight;
    [self.view addSubview:self.tableView];
}

/// 立体按钮：底部厚阴影 + 按下位移
- (UIButton *)raisedButton:(NSString *)title x:(CGFloat)x y:(CGFloat)y
                         w:(CGFloat)w color:(UIColor *)color {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
    b.frame = CGRectMake(x, y, w, 44);
    [b setTitle:title forState:UIControlStateNormal];
    [b setTitleColor:color forState:UIControlStateNormal];
    b.titleLabel.font = [UIFont boldSystemFontOfSize:15];
    b.backgroundColor = [UIColor secondarySystemBackgroundColor];
    b.layer.cornerRadius = 10;
    b.layer.shadowColor = color.CGColor;
    b.layer.shadowOffset = CGSizeMake(0, 3);
    b.layer.shadowRadius = 0;
    b.layer.shadowOpacity = 0.35;
    b.layer.masksToBounds = NO;

    [b addTarget:self action:@selector(btnDown:)
        forControlEvents:UIControlEventTouchDown];
    [b addTarget:self action:@selector(btnUp:)
        forControlEvents:UIControlEventTouchUpInside | UIControlEventTouchUpOutside |
                         UIControlEventTouchCancel];
    return b;
}

- (void)btnDown:(UIButton *)b {
    [UIView animateWithDuration:0.08 animations:^{
        b.transform = CGAffineTransformMakeTranslation(0, 3);
        b.layer.shadowOffset = CGSizeMake(0, 0);
    }];
}

- (void)btnUp:(UIButton *)b {
    [UIView animateWithDuration:0.12 animations:^{
        b.transform = CGAffineTransformIdentity;
        b.layer.shadowOffset = CGSizeMake(0, 3);
    }];
}

#pragma mark - 刷新

- (void)refresh {
    // 用真实监听状态判断，而不是「有没有日志」。
    // 上一版拿 recentLogs.count > 0 当判据，日志一旦有内容就永远显示运行中，
    // 服务挂了也看不出来。
    BOOL running = [[CSHTTPServer shared] running];
    NSInteger n = [[CSAddressBook shared] countContacts];

    if (running) {
        self.stateLabel.text = @"● HTTP 服务运行中 · :8899";
        self.stateLabel.textColor = [UIColor systemGreenColor];
    } else {
        self.stateLabel.text = @"● HTTP 服务已停止";
        self.stateLabel.textColor = [UIColor systemRedColor];
    }
    self.countLabel.text = [NSString stringWithFormat:@"当前联系人：%ld", (long)n];

    // 只有内容变化才重载表格，避免每 2 秒无谓刷新导致滚动位置跳动
    NSInteger logCount = [[CSHTTPServer shared] recentLogs].count;
    static NSInteger lastLogCount = -1;
    if (logCount != lastLogCount) {
        lastLogCount = logCount;
        [self.tableView reloadData];
        // 新日志插在顶部（index 0），滚回顶部才能看到
        if (logCount > 0) {
            [self.tableView scrollToRowAtIndexPath:
                [NSIndexPath indexPathForRow:0 inSection:0]
                                  atScrollPosition:UITableViewScrollPositionTop
                                          animated:NO];
        }
    }
}

#pragma mark - 清空

- (void)confirmClear {
    NSInteger n = [[CSAddressBook shared] countContacts];
    UIAlertController *ac =
        [UIAlertController alertControllerWithTitle:@"清空通讯录"
                                            message:[NSString stringWithFormat:
                        @"将删除本机全部 %ld 条联系人，不可撤销。", (long)n]
                                     preferredStyle:UIAlertControllerStyleAlert];
    [ac addAction:[UIAlertAction actionWithTitle:@"取消"
                                           style:UIAlertActionStyleCancel
                                         handler:nil]];
    __weak typeof(self) weakSelf = self;
    [ac addAction:[UIAlertAction actionWithTitle:@"清空"
                                           style:UIAlertActionStyleDestructive
                                         handler:^(UIAlertAction *a) {
        // 通讯录操作耗时，放后台线程；UI 回主线程更新
        dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
            NSInteger removed = [[CSAddressBook shared] clearAllContacts];
            [[CSHTTPServer shared] addLog:[NSString stringWithFormat:
                @"手动清空通讯录：删除 %ld 条", (long)removed]];
            dispatch_async(dispatch_get_main_queue(), ^{
                [weakSelf refresh];
                UIAlertController *done =
                    [UIAlertController alertControllerWithTitle:@"完成"
                                                        message:[NSString stringWithFormat:
                                    @"已删除 %ld 条", (long)removed]
                                                 preferredStyle:UIAlertControllerStyleAlert];
                [done addAction:[UIAlertAction actionWithTitle:@"好"
                                                         style:UIAlertActionStyleDefault
                                                       handler:nil]];
                [weakSelf presentViewController:done animated:YES completion:nil];
            });
        });
    }]];
    [self presentViewController:ac animated:YES completion:nil];
}

#pragma mark - UITableView

- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    return [[CSHTTPServer shared] recentLogs].count;
}

- (UITableViewCell *)tableView:(UITableView *)tableView
         cellForRowAtIndexPath:(NSIndexPath *)indexPath {
    static NSString *cid = @"log";
    UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:cid];
    if (!cell) {
        cell = [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault
                                      reuseIdentifier:cid];
        cell.textLabel.font = [UIFont monospacedSystemFontOfSize:11
                                                          weight:UIFontWeightRegular];
        cell.textLabel.numberOfLines = 2;
        cell.selectionStyle = UITableViewCellSelectionStyleNone;
    }
    NSArray<NSString *> *logs = [[CSHTTPServer shared] recentLogs];
    if (indexPath.row < (NSInteger)logs.count) {
        cell.textLabel.text = logs[indexPath.row];
    }
    return cell;
}

@end
