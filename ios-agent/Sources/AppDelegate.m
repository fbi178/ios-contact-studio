//
//  AppDelegate.m
//
#import "AppDelegate.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSSegmentDB.h"
#import "CSContactGenerator.h"
#import "CSStatusViewController.h"
#import "CSGenerateViewController.h"

// 后台保活任务的 id。
// 注意：不能用 static ... = UIBackgroundTaskInvalid 初始化 —— 它不是编译期常量。
static UIBackgroundTaskIdentifier sBgTask;

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application
didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    NSLog(@"[ContactStudio] launch begin");

    // 先加载数据，任何一侧失败都不影响 HTTP 服务与导出/清空功能
    BOOL segOK = [[CSSegmentDB shared] load];
    NSError *genErr = nil;
    BOOL genOK = [[CSContactGenerator shared] loadWithError:&genErr];
    NSLog(@"[ContactStudio] 号段库=%@(%ld 国)  姓名库=%@(%ld 语种)",
          segOK ? @"OK" : @"FAIL",
          (long)[CSSegmentDB shared].countryCount,
          genOK ? @"OK" : @"FAIL",
          (long)[CSContactGenerator shared].languageCount);

    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];

    CSGenerateViewController *genVC = [[CSGenerateViewController alloc] init];
    CSStatusViewController *statusVC = [[CSStatusViewController alloc] init];

    UITabBarController *tab = [[UITabBarController alloc] init];
    tab.viewControllers = @[
        [[UINavigationController alloc] initWithRootViewController:genVC],
        [[UINavigationController alloc] initWithRootViewController:statusVC],
    ];
    tab.selectedIndex = 0;
    self.window.rootViewController = tab;
    [self.window makeKeyAndVisible];
    NSLog(@"[ContactStudio] UI ready");

    // 启动 HTTP 服务（PC 端经 usbmuxd 隧道访问）
    BOOL ok = [[CSHTTPServer shared] startOnPort:8899];
    NSLog(@"[ContactStudio] HTTP server start = %@", ok ? @"YES" : @"NO");

    [[UIApplication sharedApplication] setIdleTimerDisabled:YES];

    NSLog(@"[ContactStudio] launch done");
    return YES;
}

- (void)applicationDidBecomeActive:(UIApplication *)application {
    NSLog(@"[ContactStudio] become active");
}

- (void)applicationDidEnterBackground:(UIApplication *)application {
    if (sBgTask != UIBackgroundTaskInvalid) return;
    sBgTask = [application beginBackgroundTaskWithExpirationHandler:^{
        if (sBgTask != UIBackgroundTaskInvalid) {
            [[UIApplication sharedApplication] endBackgroundTask:sBgTask];
            sBgTask = UIBackgroundTaskInvalid;
        }
    }];
    NSLog(@"[ContactStudio] background task = %lu", (unsigned long)sBgTask);
}

- (void)applicationWillEnterForeground:(UIApplication *)application {
    if (sBgTask != UIBackgroundTaskInvalid) {
        [application endBackgroundTask:sBgTask];
        sBgTask = UIBackgroundTaskInvalid;
    }
}

- (void)applicationWillTerminate:(UIApplication *)application {
    [[CSHTTPServer shared] stop];
}

@end
