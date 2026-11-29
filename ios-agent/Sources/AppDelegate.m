//
//  AppDelegate.m
//
#import <AVFoundation/AVFoundation.h>
#import <AudioToolbox/AudioToolbox.h>

#import "AppDelegate.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSSegmentDB.h"
#import "CSContactGenerator.h"
#import "CSStatusViewController.h"
#import "CSGenerateViewController.h"

static UIBackgroundTaskIdentifier sBgTask;

@interface AppDelegate ()
@property (nonatomic, strong) AVAudioPlayer *silentPlayer;
@property (nonatomic, strong) NSTimer *keepAliveTimer;
@end

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application
didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    NSLog(@"[ContactStudio] launch begin");

    // 先加载数据
    BOOL segOK = [[CSSegmentDB shared] load];
    NSError *genErr = nil;
    BOOL genOK = [[CSContactGenerator shared] loadWithError:&genErr];
    NSLog(@"[ContactStudio] 号段库=%@(%ld 国)  姓名库=%@(%ld 语种)",
          segOK ? @"OK" : @"FAIL", (long)[CSSegmentDB shared].countryCount,
          genOK ? @"OK" : @"FAIL", (long)[CSContactGenerator shared].languageCount);

    // 音频会话：这是让 App 在后台长期存活的关键。
    // audio 后台模式 + 播放静音音频，iOS 就不会挂起进程。
    [self setupAudioKeepAlive];

    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];

    CSGenerateViewController *genVC = [[CSGenerateViewController alloc] init];
    CSStatusViewController *statusVC = [[CSStatusViewController alloc] init];

    // TabBar 标签：图标 + 文字，立体样式在 styleTabBar 里统一处理
    UINavigationController *nav1 =
        [[UINavigationController alloc] initWithRootViewController:genVC];
    nav1.tabBarItem = [[UITabBarItem alloc]
        initWithTitle:@"生成通讯录"
                image:[self tabIcon:@"plus.circle.fill"]
        selectedImage:[self tabIcon:@"plus.circle.fill"]];

    UINavigationController *nav2 =
        [[UINavigationController alloc] initWithRootViewController:statusVC];
    nav2.tabBarItem = [[UITabBarItem alloc]
        initWithTitle:@"通讯录工坊"
                image:[self tabIcon:@"square.grid.2x2.fill"]
        selectedImage:[self tabIcon:@"square.grid.2x2.fill"]];

    UITabBarController *tab = [[UITabBarController alloc] init];
    tab.viewControllers = @[nav1, nav2];
    tab.selectedIndex = 0;
    [self styleTabBar:tab.tabBar];
    self.window.rootViewController = tab;
    [self.window makeKeyAndVisible];
    NSLog(@"[ContactStudio] UI ready");

    // 启动 HTTP 服务
    BOOL ok = [[CSHTTPServer shared] startOnPort:8899];
    NSLog(@"[ContactStudio] HTTP server start = %@", ok ? @"YES" : @"NO");

    [[UIApplication sharedApplication] setIdleTimerDisabled:YES];

    // 心跳：每 20 秒确认服务仍在监听，掉了就重启
    self.keepAliveTimer = [NSTimer scheduledTimerWithTimeInterval:20.0
                                                           target:self
                                                         selector:@selector(keepAliveTick)
                                                         userInfo:nil
                                                          repeats:YES];

    NSLog(@"[ContactStudio] launch done");
    return YES;
}

#pragma mark - 后台保活

/// 配置音频会话并播放静音音频。
/// 原理：Info.plist 声明 audio 后台模式后，只要音频在播放，
/// iOS 就不会挂起进程 —— 这是免越狱环境下最可靠的长驻方案。
- (void)setupAudioKeepAlive {
    NSError *err = nil;
    AVAudioSession *session = [AVAudioSession sharedInstance];

    // Playback + MixWithOthers：不打断用户其他音频
    BOOL ok = [session setCategory:AVAudioSessionCategoryPlayback
                       withOptions:AVAudioSessionCategoryOptionMixWithOthers
                             error:&err];
    if (!ok) {
        NSLog(@"[ContactStudio] 音频会话设置失败: %@", err);
    }
    [session setActive:YES error:&err];
    if (err) {
        NSLog(@"[ContactStudio] 音频激活失败: %@", err);
    }

    // 生成 1 秒静音 PCM，循环播放。用 WAV 头包装成合法音频。
    NSData *wav = [self silentWavData];
    NSError *perr = nil;
    self.silentPlayer = [[AVAudioPlayer alloc] initWithData:wav error:&perr];
    if (!self.silentPlayer) {
        NSLog(@"[ContactStudio] 静音播放器创建失败: %@", perr);
        return;
    }
    self.silentPlayer.numberOfLoops = -1;   // 无限循环
    self.silentPlayer.volume = 0.0;         // 完全静音
    BOOL playing = [self.silentPlayer play];
    NSLog(@"[ContactStudio] 保活音频 %@（时长 %.1fs）",
          playing ? @"已开始" : @"启动失败",
          self.silentPlayer.duration);
}

/// 构造 1 秒 8kHz 单声道 16bit 全零 PCM 的 WAV
- (NSData *)silentWavData {
    const int sampleRate = 8000;
    const int channels = 1;
    const int bitsPerSample = 16;
    const int seconds = 1;
    const int dataSize = sampleRate * channels * (bitsPerSample / 8) * seconds;

    NSMutableData *d = [NSMutableData dataWithCapacity:dataSize + 44];

    // RIFF header
    [d appendBytes:"RIFF" length:4];
    uint32_t chunkSize = 36 + dataSize;
    [d appendBytes:&chunkSize length:4];
    [d appendBytes:"WAVE" length:4];
    [d appendBytes:"fmt " length:4];
    uint32_t fmtSize = 16;
    [d appendBytes:&fmtSize length:4];
    uint16_t audioFormat = 1;   // PCM
    [d appendBytes:&audioFormat length:2];
    uint16_t ch = channels;
    [d appendBytes:&ch length:2];
    uint32_t sr = sampleRate;
    [d appendBytes:&sr length:4];
    uint32_t byteRate = sampleRate * channels * (bitsPerSample / 8);
    [d appendBytes:&byteRate length:4];
    uint16_t blockAlign = channels * (bitsPerSample / 8);
    [d appendBytes:&blockAlign length:2];
    uint16_t bps = bitsPerSample;
    [d appendBytes:&bps length:2];
    [d appendBytes:"data" length:4];
    uint32_t ds = dataSize;
    [d appendBytes:&ds length:4];

    // 全零样本
    NSMutableData *zeros = [NSMutableData dataWithLength:dataSize];
    [d appendData:zeros];
    return d;
}

- (void)keepAliveTick {
    // 音频被系统打断（来电等）时重启
    if (self.silentPlayer && !self.silentPlayer.isPlaying) {
        [[AVAudioSession sharedInstance] setActive:YES error:nil];
        [self.silentPlayer play];
        NSLog(@"[ContactStudio] 保活音频重启");
    }
    // HTTP 服务掉线则重启
    CSHTTPServer *s = [CSHTTPServer shared];
    if (!s.running) {
        [s startOnPort:8899];
        NSLog(@"[ContactStudio] HTTP 服务重启");
    }
}

#pragma mark - TabBar 样式

/// 取系统 SF Symbol，失败时返回 nil（TabBar 只显示文字）
- (UIImage *)tabIcon:(NSString *)name {
    if (@available(iOS 13.0, *)) {
        UIImage *img = [UIImage systemImageNamed:name];
        if (img) return [img imageWithRenderingMode:UIImageRenderingModeAlwaysTemplate];
    }
    return nil;
}

/// 让底部切换按钮立体化
- (void)styleTabBar:(UITabBar *)tabBar {
    tabBar.translucent = NO;
    tabBar.backgroundColor = [UIColor colorWithRed:0.086 green:0.106
                                             blue:0.129 alpha:1.0];
    if (@available(iOS 10.0, *)) {
        tabBar.unselectedItemTintColor = [UIColor colorWithWhite:0.52 alpha:1.0];
    }
    tabBar.tintColor = [UIColor colorWithRed:0.31 green:0.55
                                       blue:1.0 alpha:1.0];

    // 顶部高光线：模拟面板浮起的边缘
    CALayer *topLine = [CALayer layer];
    topLine.frame = CGRectMake(0, 0, [UIScreen mainScreen].bounds.size.width, 1.5);
    topLine.backgroundColor = [UIColor colorWithWhite:1.0 alpha:0.14].CGColor;
    [tabBar.layer addSublayer:topLine];

    // 向上投影：让 TabBar 看起来是浮在内容之上的立体块
    tabBar.layer.shadowColor = [UIColor blackColor].CGColor;
    tabBar.layer.shadowOffset = CGSizeMake(0, -3);
    tabBar.layer.shadowRadius = 10;
    tabBar.layer.shadowOpacity = 0.45;
    tabBar.layer.masksToBounds = NO;
}

#pragma mark - 生命周期

- (void)applicationDidBecomeActive:(UIApplication *)application {
    NSLog(@"[ContactStudio] become active");
    [[AVAudioSession sharedInstance] setActive:YES error:nil];
    if (self.silentPlayer && !self.silentPlayer.isPlaying) {
        [self.silentPlayer play];
    }
}

- (void)applicationDidEnterBackground:(UIApplication *)application {
    NSLog(@"[ContactStudio] enter background");
    // 双保险：beginBackgroundTask 拖住进程，同时保活音频继续
    if (sBgTask != UIBackgroundTaskInvalid) return;
    sBgTask = [application beginBackgroundTaskWithExpirationHandler:^{
        if (sBgTask != UIBackgroundTaskInvalid) {
            [[UIApplication sharedApplication] endBackgroundTask:sBgTask];
            sBgTask = UIBackgroundTaskInvalid;
        }
    }];
    if (self.silentPlayer && !self.silentPlayer.isPlaying) {
        [self.silentPlayer play];
    }
}

- (void)applicationWillEnterForeground:(UIApplication *)application {
    if (sBgTask != UIBackgroundTaskInvalid) {
        [application endBackgroundTask:sBgTask];
        sBgTask = UIBackgroundTaskInvalid;
    }
}

- (void)applicationWillTerminate:(UIApplication *)application {
    [self.keepAliveTimer invalidate];
    [self.silentPlayer stop];
    [[CSHTTPServer shared] stop];
}

@end
