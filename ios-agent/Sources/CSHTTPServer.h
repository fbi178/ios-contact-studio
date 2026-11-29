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

/// 状态提供者：填充 out 字典（避免 block 返回值在 ARC 下的类型推断问题）
typedef void (^CSStatusHandler)(NSMutableDictionary *out);

@interface CSHTTPServer : NSObject

+ (instancetype)shared;

/// 监听端口，默认 8899
- (BOOL)startOnPort:(uint16_t)port;
- (void)stop;

/// UI 用来刷新状态
- (void)setStatusProvider:(nullable CSStatusHandler)provider;

/// 最近一次操作日志（供 UI 展示）
- (NSArray<NSString *> *)recentLogs;

/// 追加一条日志（同时写 NSLog 与 /var/mobile/Documents/ContactStudioAgent.log）
- (void)addLog:(NSString *)line;

/// 服务是否在监听（供心跳自愈判断）
@property (nonatomic, readonly) BOOL running;

@end

NS_ASSUME_NONNULL_END
