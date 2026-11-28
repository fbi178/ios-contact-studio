//
//  main.m
//  ContactStudio Agent
//
//  设备端通讯录工作器
//  ------------------------------------------------------------------
//  设计要点：
//   * 用 AddressBook.framework 的公开 API 写入，等价于手工点「新建联系人」
//     → addressbookd 内存与磁盘天然一致，不需要还原/重启，不会影响 SpringBoard
//   * 内置极简 HTTP 服务（8899），由 PC 经 usbmuxd 端口转发调用
//   * 同时提供本地界面作为兜底（显示状态、手动触发）
//
//  重要：早期版本尝试用 MobileBackup2 还原 AddressBook.sqlitedb 的路线已废弃，
//  实测会被 addressbookd 内存回写覆盖，且 restore 会破坏 SpringBoard 状态。
//

#import <UIKit/UIKit.h>
#import "AppDelegate.h"

int main(int argc, char *argv[]) {
    NSString *appDelegateClassName;
    @autoreleasepool {
        appDelegateClassName = NSStringFromClass([AppDelegate class]);
    }
    return UIApplicationMain(argc, argv, nil, appDelegateClassName);
}
