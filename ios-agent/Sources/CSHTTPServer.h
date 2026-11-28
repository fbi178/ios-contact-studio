//
//  CSHTTPServer.h
//  内置极简 HTTP 服务（8899）
//
//  由 PC 端经 usbmuxd 的 TCP 隧道访问：
//    GET  /ping      健康检查 + 版本 + 联系人数量
//    GET  /status    详细状态
//    GET  /contacts  导出全部联系人
//    POST /import    {mode, skip_duplicates, contacts:[...]}
//    POST /clear     清空通讯录
//
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

typedef void (^CSStatusHandler)(NSDictionary *status);

@interface CSHTTPServer : NSObject

+ (instancetype)shared;

/// 监听端口，默认 8899
- (BOOL)startOnPort:(uint16_t)port;
- (void)stop;

/// UI 用来刷新状态
- (void)setStatusProvider:(CSStatusHandler)provider;

/// 最近一次操作日志（供 UI 展示）
- (NSArray<NSString *> *)recentLogs;

@end

NS_ASSUME_NONNULL_END
