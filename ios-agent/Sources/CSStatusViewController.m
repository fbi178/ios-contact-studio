//
//  CSStatusViewController.m
//  设备端状态界面
//
//  兜底用途：确认服务在跑、看实时日志、手动清空。
//

#import "CSStatusViewController.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"

@interface CSStatusViewController () <UITableViewDataSource, UITableViewDelegate>
@property (nonatomic, strong) UILabel *stateLabel;
@property (nonatomic, strong) UILabel *countLabel;
@property (nonatomic, strong) UITableView *tableView;
@property (nonatomic, strong) NSTimer *timer;
@end

@implementation CSStatusViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    // 标题只保留导航栏这一处，避免与页内手绘标题重复
    self.title = @"通讯录工坊";
    self.navigationController.navigationBar.prefersLargeTitles = YES;
    self.navigationItem.largeTitleDisplayMode = UINavigationItemLargeTitleDisplayModeAlways;
    self.view.backgroundColor = [UIColor systemBackgroundColor];

    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: buildUI 开始"];
    [self buildUI];
    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: buildUI 完成"];

    // 注意：这里的 block 会被拷贝保存，不能在内部强引用 self，
    // 否则 VC 与 server 互相持有。只捕获必要的外部对象。
    [[CSHTTPServer shared] setStatusProvider:^(NSMutableDictionary *out) {
        out[@"ok"] = @YES;
        out[@"contacts"] = @([[CSAddressBook shared] countContacts]);
        NSArray *logs = [[CSHTTPServer shared] recentLogs];
        out[@"logs"] = logs ?: @[];
    }];
    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: statusProvider 已注册"];

    self.timer = [NSTimer scheduledTimerWithTimeInterval:2.0
                                                 target:self
                                               selector:@selector(refresh)
                                               userInfo:nil
                                                repeats:YES];
    [self refresh];
    [[CSHTTPServer shared] addLog:@"VC viewDidLoad: 完成"];
}

- (void)viewWillDisappear:(BOOL)viewWillDisappear {
    [super viewWillDisappear:viewWillDisappear];
    [self.timer invalidate];
    self.timer = nil;
}

- (void)buildUI {
    CGFloat w = self.view.bounds.size.width;
    // 页内不再画标题 —— 导航栏已有「通讯录工坊」。
    // 原先这里还有个 24pt 的手绘标题，与大标题叠在一起重复显示。
    CGFloat y = 12;

    self.stateLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 24)];
    self.stateLabel.font = [UIFont systemFontOfSize:15];
    self.stateLabel.textColor = [UIColor secondaryLabelColor];
    [self.view addSubview:self.stateLabel];
    y += 30;

    self.countLabel = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 30)];
    self.countLabel.font = [UIFont monospacedDigitSystemFontOfSize:17 weight:UIFontWeightMedium];
    [self.view addSubview:self.countLabel];
    y += 44;

    UIButton *refreshBtn = [UIButton buttonWithType:UIButtonTypeSystem];
    refreshBtn.frame = CGRectMake(20, y, 110, 40);
    [refreshBtn setTitle:@"刷新" forState:UIControlStateNormal];
    refreshBtn.backgroundColor = [UIColor secondarySystemBackgroundColor];
    refreshBtn.layer.cornerRadius = 10;
    [refreshBtn addTarget:self action:@selector(refresh) forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:refreshBtn];

    UIButton *clearBtn = [UIButton buttonWithType:UIButtonTypeSystem];
    clearBtn.frame = CGRectMake(140, y, 140, 40);
    [clearBtn setTitle:@"清空通讯录" forState:UIControlStateNormal];
    [clearBtn setTitleColor:[UIColor systemRedColor] forState:UIControlStateNormal];
    clearBtn.backgroundColor = [UIColor secondarySystemBackgroundColor];
    clearBtn.layer.cornerRadius = 10;
    [clearBtn addTarget:self action:@selector(confirmClear) forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:clearBtn];
    y += 52;

    UILabel *hint = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 60)];
    hint.numberOfLines = 0;
    hint.font = [UIFont systemFontOfSize:13];
    hint.textColor = [UIColor tertiaryLabelColor];
    hint.text = @"保持本 App 在前台或后台驻留，PC 端即可通过 USB 调用。\n端口 8899 · 由 usbmuxd 隧道接入。";
    [self.view addSubview:hint];
    y += 68;

    UILabel *logTitle = [[UILabel alloc] initWithFrame:CGRectMake(20, y, w - 40, 24)];
    logTitle.text = @"实时日志";
    logTitle.font = [UIFont boldSystemFontOfSize:15];
    [self.view addSubview:logTitle];
    y += 28;

    self.tableView = [[UITableView alloc] initWithFrame:CGRectMake(0, y, w, self.view.bounds.size.height - y)
                                                  style:UITableViewStylePlain];
    self.tableView.dataSource = self;
    self.tableView.delegate = self;
    self.tableView.rowHeight = 34;
    [self.view addSubview:self.tableView];
}

- (void)refresh {
    NSInteger n = [[CSAddressBook shared] countContacts];
    self.countLabel.text = [NSString stringWithFormat:@"当前联系人：%ld", (long)n];
    BOOL running = [[CSHTTPServer shared] recentLogs].count > 0;
    self.stateLabel.text = running ? @"HTTP 服务运行中 · :8899" : @"服务状态未知";
    self.stateLabel.textColor = running ? [UIColor systemGreenColor] : [UIColor systemOrangeColor];
    [self.tableView reloadData];
}

- (void)confirmClear {
    UIAlertController *ac = [UIAlertController alertControllerWithTitle:@"清空通讯录"
                                                               message:@"将删除本机全部联系人，不可撤销。"
                                                        preferredStyle:UIAlertControllerStyleAlert];
    [ac addAction:[UIAlertAction actionWithTitle:@"取消" style:UIAlertActionStyleCancel handler:nil]];
    __weak typeof(self) weakSelf = self;
    [ac addAction:[UIAlertAction actionWithTitle:@"清空" style:UIAlertActionStyleDestructive
                                         handler:^(UIAlertAction *a) {
        NSInteger removed = [[CSAddressBook shared] clearAllContacts];
        [weakSelf refresh];
        UIAlertController *done = [UIAlertController alertControllerWithTitle:@"完成"
                                                                     message:[NSString stringWithFormat:@"已删除 %ld 条", (long)removed]
                                                              preferredStyle:UIAlertControllerStyleAlert];
        [done addAction:[UIAlertAction actionWithTitle:@"好" style:UIAlertActionStyleDefault handler:nil]];
        [weakSelf presentViewController:done animated:YES completion:nil];
    }]];
    [self presentViewController:ac animated:YES completion:nil];
}

#pragma mark - UITableView

- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    return [[CSHTTPServer shared] recentLogs].count;
}

- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)indexPath {
    static NSString *cid = @"log";
    UITableViewCell *cell = [tableView dequeueReusableCellWithIdentifier:cid];
    if (!cell) {
        cell = [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:cid];
        cell.textLabel.font = [UIFont monospacedSystemFontOfSize:11 weight:UIFontWeightRegular];
        cell.textLabel.numberOfLines = 2;
    }
    NSArray<NSString *> *logs = [[CSHTTPServer shared] recentLogs];
    if (indexPath.row < (NSInteger)logs.count) {
        cell.textLabel.text = logs[indexPath.row];
    }
    return cell;
}

@end
