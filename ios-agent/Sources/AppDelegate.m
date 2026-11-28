//
//  AppDelegate.m
//
#import "AppDelegate.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSStatusViewController.h"

// 后台保活任务的 id。用静态变量而非 __block，
// 避免 block 持有自身变量造成的生命周期混乱。
// 注意：不能用 static ... = UIBackgroundTaskInvalid 初始化 —— 它不是编译期常量，
// 会报 "initializer element is not a compile-time constant"。
// 静态变量默认零初始化，UIBackgroundTaskInvalid 恰好也是 0，语义一致。
static UIBackgroundTaskIdentifier sBgTask;

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application
didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    NSLog(@"[ContactStudio] launch begin");

    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];

    CSStatusViewController *vc = [[CSStatusViewController alloc] init];
    UINavigationController *nav = [[UINavigationController alloc] initWithRootViewController:vc];
    nav.navigationBar.translucent = NO;
    self.window.rootViewController = nav;
    [self.window makeKeyAndVisible];
    NSLog(@"[ContactStudio] UI ready");

    // 启动 HTTP 服务（PC 端经 usbmuxd 隧道访问）
    BOOL ok = [[CSHTTPServer shared] startOnPort:8899];
    NSLog(@"[ContactStudio] HTTP server start = %@", ok ? @"YES" : @"NO");

    // 后台保活：允许长时间驻留，避免 PC 调用时被挂起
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
