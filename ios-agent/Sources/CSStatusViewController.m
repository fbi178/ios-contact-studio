//
//  CSStatusViewController.m
//  设备端状态界面
//
//  用途：确认服务在跑、看实时日志、手动清空通讯录。
//
//  === 布局方案（本版重写）===
//  上一版把状态、按钮、日志标题都直接 addSubview 到 self.view 上，y 从 12 起算。
//  但导航栏开启大标题后，大标题占据屏幕 y≈44~96 这一段，
//  而 self.view 的坐标原点就在 44，于是内容正好压在大标题上 —— 标题显示不全。
//
//  现在改为：整个页面就是一张 UITableView，
//  状态信息 / 按钮 / 提示 全部放进 tableHeaderView。
//  这样：
//    · 表格自带 contentInset，内容天然从大标题下方开始
//    · 上滑时大标题自动收起，空间还给日志列表
//    · 日志行就是表格的 cell，滚动、刷新都符合系统习惯
//

#import "CSStatusViewController.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSVersion.h"

@interface CSStatusViewController () <UITableViewDataSource, UITableViewDelegate>
@property (nonatomic, strong) UITableView *tableView;
@property (nonatomic, strong) UIView *header;
@property (nonatomic, strong) UILabel *stateLabel;
@property (nonatomic, strong) UILabel *versionLabel;
@property (nonatomic, strong) UILabel *countLabel;
@property (nonatomic, strong) UILabel *logTitleLabel;
@property (nonatomic, strong) NSTimer *timer;
@property (nonatomic, assign) NSInteger lastLogCount;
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

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [self startTimer];
    [self refresh];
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
    // 滚动时不阻塞刷新
    [[NSRunLoop currentRunLoop] addTimer:self.timer forMode:NSRunLoopCommonModes];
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

    // 整页就是一张表格：内容从大标题下方开始，上滑大标题自动收起
    self.tableView = [[UITableView alloc] initWithFrame:self.view.bounds
                                                  style:UITableViewStylePlain];
    self.tableView.dataSource = self;
    self.tableView.delegate = self;
    self.tableView.rowHeight = UITableViewAutomaticDimension;
    self.tableView.estimatedRowHeight = 44;
    self.tableView.separatorInset = UIEdgeInsetsMake(0, 16, 0, 16);
    self.tableView.autoresizingMask = UIViewAutoresizingFlexibleWidth |
                                      UIViewAutoresizingFlexibleHeight;
    // 让表格自动避让导航栏与大标题
    self.tableView.contentInsetAdjustmentBehavior =
        UIScrollViewContentInsetAdjustmentAutomatic;
    [self.view addSubview:self.tableView];

    [self buildHeaderWithWidth:w];
}

/// 顶部信息区：状态、版本、联系人数、按钮、提示、日志小标题
- (void)buildHeaderWithWidth:(CGFloat)w {
    UIView *h = [[UIView alloc] initWithFrame:CGRectMake(0, 0, w, 0)];
    h.backgroundColor = [UIColor systemBackgroundColor];
    CGFloat pad = 20;
    CGFloat cw = w - pad * 2;
    CGFloat y = 8;

    // 服务状态
    self.stateLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 24)];
    self.stateLabel.font = [UIFont systemFontOfSize:15 weight:UIFontWeightMedium];
    [h addSubview:self.stateLabel];
    y += 26;

    // 版本
    self.versionLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 18)];
    self.versionLabel.font = [UIFont monospacedSystemFontOfSize:11
                                                        weight:UIFontWeightRegular];
    self.versionLabel.textColor = [UIColor tertiaryLabelColor];
    self.versionLabel.text = [NSString stringWithFormat:@"%@ · 构建 %@",
                              CSAppVersionFull, CSBuildDate];
    [h addSubview:self.versionLabel];
    y += 26;

    // 联系人数
    self.countLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 32)];
    self.countLabel.font = [UIFont monospacedDigitSystemFontOfSize:19
                                                            weight:UIFontWeightSemibold];
    [h addSubview:self.countLabel];
    y += 42;

    // 按钮
    UIButton *refreshBtn = [self raisedButton:@"刷新"
                                            x:pad y:y w:100
                                        color:[UIColor systemBlueColor]];
    [refreshBtn addTarget:self action:@selector(refresh)
         forControlEvents:UIControlEventTouchUpInside];
    [h addSubview:refreshBtn];

    UIButton *clearBtn = [self raisedButton:@"清空通讯录"
                                          x:pad + 112 y:y w:132
                                      color:[UIColor systemRedColor]];
    [clearBtn addTarget:self action:@selector(confirmClear)
       forControlEvents:UIControlEventTouchUpInside];
    [h addSubview:clearBtn];
    y += 56;

    // 提示
    UILabel *hint = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 46)];
    hint.numberOfLines = 0;
    hint.font = [UIFont systemFontOfSize:12];
    hint.textColor = [UIColor tertiaryLabelColor];
    hint.text = @"保持本 App 在前台或后台驻留，PC 端即可通过 USB 调用。\n"
                 "端口 8899 · 由 usbmuxd 隧道接入。";
    [h addSubview:hint];
    y += 54;

    // 日志小标题（含条数）
    self.logTitleLabel = [[UILabel alloc] initWithFrame:CGRectMake(pad, y, cw, 24)];
    self.logTitleLabel.font = [UIFont boldSystemFontOfSize:15];
    self.logTitleLabel.text = @"实时日志";
    [h addSubview:self.logTitleLabel];
    y += 30;

    // 分隔线
    UIView *line = [[UIView alloc] initWithFrame:CGRectMake(pad, y - 1, cw, 0.5)];
    line.backgroundColor = [UIColor separatorColor];
    [h addSubview:line];

    h.frame = CGRectMake(0, 0, w, y);
    self.header = h;
    self.tableView.tableHeaderView = h;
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
    b.layer.shadowOpacity = 0.32;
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
    BOOL running = [[CSHTTPServer shared] running];
    NSInteger n = [[CSAddressBook shared] countContacts];
    NSArray<NSString *> *logs = [[CSHTTPServer shared] recentLogs];

    if (running) {
        self.stateLabel.text = @"● HTTP 服务运行中 · :8899";
        self.stateLabel.textColor = [UIColor systemGreenColor];
    } else {
        self.stateLabel.text = @"● HTTP 服务已停止";
        self.stateLabel.textColor = [UIColor systemRedColor];
    }
    self.countLabel.text = [NSString stringWithFormat:@"当前联系人：%ld", (long)n];
    self.logTitleLabel.text = [NSString stringWithFormat:@"实时日志 · %lu 条",
                               (unsigned long)logs.count];

    // 只有条数变化才重载，避免每 2 秒刷新打断滚动
    if ((NSInteger)logs.count != self.lastLogCount) {
        self.lastLogCount = (NSInteger)logs.count;
        [self.tableView reloadData];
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
        // 通讯录操作耗时，放后台；UI 回主线程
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

- (NSInteger)tableView:(UITableView *)tableView
 numberOfRowsInSection:(NSInteger)section {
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
        cell.textLabel.numberOfLines = 0;
        cell.selectionStyle = UITableViewCellSelectionStyleNone;
    }
    NSArray<NSString *> *logs = [[CSHTTPServer shared] recentLogs];
    if (indexPath.row < (NSInteger)logs.count) {
        cell.textLabel.text = logs[indexPath.row];
    }
    return cell;
}

@end
