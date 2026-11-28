//
//  AppDelegate.m
//
#import "AppDelegate.h"
#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSStatusViewController.h"

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application
didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];

    CSStatusViewController *vc = [[CSStatusViewController alloc] init];
    UINavigationController *nav = [[UINavigationController alloc] initWithRootViewController:vc];
    nav.navigationBar.translucent = NO;
    self.window.rootViewController = nav;
    [self.window makeKeyAndVisible];

    // 启动 HTTP 服务（PC 端经 usbmuxd 隧道访问）
    [[CSHTTPServer shared] startOnPort:8899];

    // 后台保活：允许长时间驻留，避免 PC 调用时被挂起
    [[UIApplication sharedApplication] setIdleTimerDisabled:YES];
    return YES;
}

- (void)applicationDidEnterBackground:(UIApplication *)application {
    // 申请后台任务，尽量延长存活时间
    __block UIBackgroundTaskIdentifier task = UIBackgroundTaskInvalid;
    task = [application beginBackgroundTaskWithExpirationHandler:^{
        [application endBackgroundTask:task];
        task = UIBackgroundTaskInvalid;
    }];
}

- (void)applicationWillTerminate:(UIApplication *)application {
    [[CSHTTPServer shared] stop];
}

@end
