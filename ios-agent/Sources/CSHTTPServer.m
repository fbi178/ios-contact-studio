//
//  CSHTTPServer.m
//  内置极简 HTTP 服务
//
//  不依赖第三方库：自己用 CFSocket + GCD 实现一个够用的 HTTP/1.1 服务器。
//  只处理 POST/GET + JSON，够 PC 端调用即可。
//

#import "CSHTTPServer.h"
#import "CSAddressBook.h"
#import "CSSegmentDB.h"
#import "CSContactGenerator.h"
#import "CSVersion.h"

#import <sys/socket.h>
#import <netinet/in.h>
#import <arpa/inet.h>
#import <unistd.h>

static const NSInteger kMaxHeaderBytes = 64 * 1024;

@interface CSHTTPServer ()
@property (nonatomic, assign) uint16_t port;
@property (nonatomic, assign) int listenFD;
@property (nonatomic, strong) dispatch_queue_t acceptQueue;
@property (nonatomic, strong) dispatch_queue_t workQueue;
@property (nonatomic, assign, readwrite) BOOL running;
@property (nonatomic, strong) NSMutableArray<NSString *> *logs;
@property (nonatomic, strong) NSLock *logLock;
@property (nonatomic, copy, nullable) CSStatusHandler statusProvider;
@property (nonatomic, strong) NSLock *abLock;
@end

@implementation CSHTTPServer

// statusProvider 有自定义 setter，必须显式合成以保证 _statusProvider 存在
@synthesize statusProvider = _statusProvider;

+ (instancetype)shared {
    static CSHTTPServer *inst;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ inst = [[CSHTTPServer alloc] init]; });
    return inst;
}

- (instancetype)init {
    if (self = [super init]) {
        _listenFD = -1;
        _logs = [NSMutableArray array];
        _logLock = [[NSLock alloc] init];
        _abLock = [[NSLock alloc] init];
        _acceptQueue = dispatch_queue_create("cs.http.accept", DISPATCH_QUEUE_SERIAL);
        _workQueue = dispatch_queue_create("cs.http.work", DISPATCH_QUEUE_CONCURRENT);
    }
    return self;
}

#pragma mark - 日志

/// 持久化日志文件：/var/mobile/Documents/ContactStudioAgent.log
/// 卸载重装不影响，PC 端可经 WebDAV 直接读取，用于排查设备端问题。
static NSString *CSLogFilePath(void) {
    return @"/var/mobile/Documents/ContactStudioAgent.log";
}

- (void)addLog:(NSString *)line {
    NSDateFormatter *fmt = [[NSDateFormatter alloc] init];
    fmt.dateFormat = @"yyyy-MM-dd HH:mm:ss.SSS";
    NSString *entry = [NSString stringWithFormat:@"[%@] %@",
                       [fmt stringFromDate:[NSDate date]], line];

    // 1) 内存环形缓冲（供 UI 与 /status 使用）
    [self.logLock lock];
    [self.logs insertObject:entry atIndex:0];
    if (self.logs.count > 200) [self.logs removeLastObject];
    [self.logLock unlock];

    // 2) syslog，便于 PC 端 idevicesyslog / Console 观察
    NSLog(@"[ContactStudio] %@", line);

    // 3) 落盘追加
    NSString *path = CSLogFilePath();
    FILE *fp = fopen(path.fileSystemRepresentation, "a");
    if (fp) {
        NSString *out = [entry stringByAppendingString:@"\n"];
        fputs(out.UTF8String, fp);
        fclose(fp);
    }
}

- (NSArray<NSString *> *)recentLogs {
    [self.logLock lock];
    NSArray *copy = [self.logs copy];
    [self.logLock unlock];
    return copy;
}

#pragma mark - 生命周期

- (void)setStatusProvider:(nullable CSStatusHandler)provider {
    // 注意：必须写 _statusProvider 而不是 self.statusProvider。
    // 用 self.statusProvider = provider 会再次进入本 setter，
    // 造成无限递归 → 栈溢出 → KERN_PROTECTION_FAILURE 崩溃。
    // （v1.0.0 首个 tipa 就是死在这里，崩溃栈 511 层全是本方法。）
    @synchronized (self) {
        _statusProvider = [provider copy];
    }
}

- (BOOL)startOnPort:(uint16_t)port {
    if (self.running) {
        [self addLog:[NSString stringWithFormat:@"服务已在运行 :%d", self.port]];
        return YES;
    }
    self.port = port;
    [self addLog:[NSString stringWithFormat:@"startOnPort:%d 开始", port]];

    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        [self addLog:[NSString stringWithFormat:@"socket() 失败 errno=%d", errno]];
        return NO;
    }
    int on = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);   // 仅本机，靠 usbmuxd 隧道进来

    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        int e = errno;
        close(fd);
        [self addLog:[NSString stringWithFormat:@"bind(:%d) 失败 errno=%d %s",
                      port, e, strerror(e)]];
        return NO;
    }
    if (listen(fd, 16) < 0) {
        int e = errno;
        close(fd);
        [self addLog:[NSString stringWithFormat:@"listen() 失败 errno=%d %s",
                      e, strerror(e)]];
        return NO;
    }

    self.listenFD = fd;
    self.running = YES;
    [self addLog:[NSString stringWithFormat:@"HTTP 服务已启动 :%d (fd=%d)", port, fd]];

    __weak CSHTTPServer *weakSelf = self;
    dispatch_async(self.acceptQueue, ^{
        // 用强引用持有单例直到循环结束；本类是 singleton，不会被释放，
        // 但仍按规范判空，避免极端情况下对 nil 发消息。
        __strong CSHTTPServer *strongSelf = weakSelf;
        if (strongSelf == nil) return;
        while (strongSelf.running) {
            struct sockaddr_in peer;
            socklen_t len = sizeof(peer);
            int client = accept(strongSelf.listenFD, (struct sockaddr *)&peer, &len);
            if (client < 0) {
                if (!strongSelf.running) break;
                usleep(50 * 1000);
                continue;
            }
            dispatch_async(strongSelf.workQueue, ^{
                __strong CSHTTPServer *inner = weakSelf;
                if (inner) {
                    [inner handleClient:client];
                } else {
                    close(client);
                }
            });
        }
    });
    return YES;
}

- (void)stop {
    if (!self.running) return;
    self.running = NO;
    if (self.listenFD >= 0) {
        shutdown(self.listenFD, SHUT_RDWR);
        close(self.listenFD);
        self.listenFD = -1;
    }
    [self addLog:@"HTTP 服务已停止"];
}

#pragma mark - 连接处理

static BOOL CSRecvAll(int fd, void *buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        ssize_t r = recv(fd, (char *)buf + got, n - got, 0);
        if (r <= 0) return NO;
        got += (size_t)r;
    }
    return YES;
}

- (void)handleClient:(int)fd {
    @autoreleasepool {
        // 读 header（直到 \r\n\r\n）
        NSMutableData *buf = [NSMutableData data];
        char tmp[4096];
        NSData *sep = [@"\r\n\r\n" dataUsingEncoding:NSUTF8StringEncoding];
        while (buf.length < kMaxHeaderBytes) {
            ssize_t r = recv(fd, tmp, sizeof(tmp), 0);
            if (r <= 0) break;
            [buf appendBytes:tmp length:(NSUInteger)r];
            NSRange range = [buf rangeOfData:sep options:0 range:NSMakeRange(0, buf.length)];
            if (range.location != NSNotFound) break;
        }
        NSRange sepRange = [buf rangeOfData:sep options:0 range:NSMakeRange(0, buf.length)];
        if (sepRange.location == NSNotFound) {
            [self sendJSON:fd status:400 body:@{@"ok": @NO, @"error": @"bad request"}];
            close(fd);
            return;
        }
        NSUInteger headerEnd = sepRange.location + sepRange.length;
        NSString *headerStr = [[NSString alloc] initWithData:[buf subdataWithRange:NSMakeRange(0, sepRange.location)]
                                                    encoding:NSUTF8StringEncoding] ?: @"";
        NSArray<NSString *> *lines = [headerStr componentsSeparatedByString:@"\r\n"];
        if (!lines.count) {
            [self sendJSON:fd status:400 body:@{@"ok": @NO, @"error": @"bad request"}];
            close(fd);
            return;
        }
        NSArray<NSString *> *reqLine = [lines[0] componentsSeparatedByString:@" "];
        if (reqLine.count < 2) {
            [self sendJSON:fd status:400 body:@{@"ok": @NO, @"error": @"bad request"}];
            close(fd);
            return;
        }
        NSString *method = reqLine[0];
        NSString *path = reqLine[1];

        NSUInteger contentLength = 0;
        for (NSUInteger i = 1; i < lines.count; i++) {
            NSRange colon = [lines[i] rangeOfString:@":"];
            if (colon.location == NSNotFound) continue;
            NSString *k = [[lines[i] substringToIndex:colon.location] lowercaseString];
            NSString *v = [[lines[i] substringFromIndex:colon.location + 1]
                           stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceCharacterSet]];
            if ([k isEqualToString:@"content-length"]) contentLength = (NSUInteger)[v integerValue];
            if (contentLength > 128 * 1024 * 1024) {
                [self sendJSON:fd status:413 body:@{@"ok": @NO, @"error": @"payload too large"}];
                close(fd);
                return;
            }
        }

        NSMutableData *body = [NSMutableData data];
        if (buf.length > headerEnd) {
            [body appendData:[buf subdataWithRange:NSMakeRange(headerEnd, buf.length - headerEnd)]];
        }
        while (body.length < contentLength) {
            ssize_t r = recv(fd, tmp, sizeof(tmp), 0);
            if (r <= 0) break;
            [body appendBytes:tmp length:(NSUInteger)r];
        }

        NSDictionary *json = @{};
        if (body.length) {
            id parsed = [NSJSONSerialization JSONObjectWithData:body options:0 error:NULL];
            if ([parsed isKindOfClass:[NSDictionary class]]) json = parsed;
        }

        [self route:fd method:method path:path body:json];
        close(fd);
    }
}

- (void)route:(int)fd method:(NSString *)method path:(NSString *)path body:(NSDictionary *)json {
    NSString *p = path;
    NSRange q = [p rangeOfString:@"?"];
    if (q.location != NSNotFound) p = [p substringToIndex:q.location];

    if ([p isEqualToString:@"/ping"]) {
        CSAddressBook *ab = [CSAddressBook shared];
        NSInteger n = [ab countContacts];
        CSContactGenerator *gen = [CSContactGenerator shared];
        CSSegmentDB *seg = [CSSegmentDB shared];
        [self addLog:[NSString stringWithFormat:@"ping -> %ld 位联系人", (long)n]];
        [self sendJSON:fd status:200 body:@{
            @"ok": @YES,
            @"app": @"ContactStudioAgent",
            @"version": CSAppVersion,
            @"build": CSAppBuild,
            @"versionFull": CSAppVersionFull,
            @"buildDate": @(__DATE__),
            @"contacts": @(n),
            @"port": @(self.port),
            // 设备端生成能力
            @"genReady": @(gen.loaded),
            @"languages": @(gen.languageCount),
            @"emailCombos": @(gen.emailComboCount),
            @"companyCombos": @(gen.companyComboCount),
            @"segReady": @(seg.loaded),
            @"segCountries": @(seg.countryCount),
        }];
        return;
    }

    // ---- 生成能力自检 ----
    if ([p isEqualToString:@"/gen/info"]) {
        CSContactGenerator *gen = [CSContactGenerator shared];
        CSSegmentDB *seg = [CSSegmentDB shared];
        NSError *e = nil;
        if (!gen.loaded) [gen loadWithError:&e];
        if (!seg.loaded) [seg load];
        NSArray *regions = [seg allRegions];
        [self sendJSON:fd status:200 body:@{
            @"ok": @(gen.loaded && seg.loaded),
            @"languages": [gen allLanguages] ?: @[],
            @"languageCount": @(gen.languageCount),
            @"emailCombos": @(gen.emailComboCount),
            @"companyCombos": @(gen.companyComboCount),
            @"segCountries": @(seg.countryCount),
            @"regions": regions,
            @"titles": @(30),
        }];
        return;
    }

    // ---- 预览生成结果（不写库）----
    if ([p isEqualToString:@"/gen/preview"] && [method isEqualToString:@"POST"]) {
        CSGenOptions *opts = [self genOptionsFromJSON:json];
        NSArray<CSGenContact *> *list = [[CSContactGenerator shared] generate:opts];
        NSMutableArray *arr = [NSMutableArray arrayWithCapacity:list.count];
        for (CSGenContact *c in list) {
            [arr addObject:[c dictionaryRepresentation]];
        }
        [self addLog:[NSString stringWithFormat:@"gen/preview -> %lu 条", (unsigned long)arr.count]];
        [self sendJSON:fd status:200 body:@{
            @"ok": @YES,
            @"count": @(arr.count),
            @"contacts": arr,
        }];
        return;
    }

    // ---- 生成并直接写入通讯录 ----
    if ([p isEqualToString:@"/gen/import"] && [method isEqualToString:@"POST"]) {
        [self handleGenImport:fd json:json];
        return;
    }

    if ([p isEqualToString:@"/status"]) {
        NSMutableDictionary *out = [NSMutableDictionary dictionary];
        CSStatusHandler provider = self.statusProvider;
        if (provider) {
            provider(out);
        }
        if (!out[@"ok"]) out[@"ok"] = @YES;
        [self sendJSON:fd status:200 body:out];
        return;
    }

    if ([p isEqualToString:@"/contacts"]) {
        [self.abLock lock];
        NSArray *all = [[CSAddressBook shared] exportAllContacts];
        [self.abLock unlock];
        [self addLog:[NSString stringWithFormat:@"export %lu 条", (unsigned long)all.count]];
        [self sendJSON:fd status:200 body:@{@"ok": @YES, @"count": @(all.count), @"contacts": all}];
        return;
    }

    if ([p isEqualToString:@"/import"] && [method isEqualToString:@"POST"]) {
        NSArray *contacts = json[@"contacts"];
        BOOL skipDup = [json[@"skip_duplicates"] boolValue];
        NSString *mode = json[@"mode"] ?: @"append";
        if (![contacts isKindOfClass:[NSArray class]]) {
            [self sendJSON:fd status:400 body:@{@"ok": @NO, @"error": @"contacts 必须是数组"}];
            return;
        }
        [self addLog:[NSString stringWithFormat:@"import %lu 条 (mode=%@, skipDup=%d)",
                      (unsigned long)contacts.count, mode, skipDup]];

        [self.abLock lock];
        NSInteger cleared = 0;
        if ([mode isEqualToString:@"replace"]) {
            cleared = [[CSAddressBook shared] clearAllContacts];
            [self addLog:[NSString stringWithFormat:@"replace 模式：先清空 %ld 条", (long)cleared]];
        }
        CSImportResult *res = [[CSAddressBook shared] importContacts:contacts skipDup:skipDup];
        [self.abLock unlock];

        NSMutableDictionary *out = [[res dictionaryRepresentation] mutableCopy];
        out[@"ok"] = @(res.failed == 0);
        out[@"cleared"] = @(cleared);
        out[@"mode"] = mode;
        [self addLog:[NSString stringWithFormat:@"import 完成: 成功 %ld / 跳过 %ld / 失败 %ld",
                      (long)res.imported, (long)res.skippedDuplicate, (long)res.failed]];
        [self sendJSON:fd status:200 body:out];
        return;
    }

    if ([p isEqualToString:@"/clear"] && [method isEqualToString:@"POST"]) {
        [self.abLock lock];
        NSInteger removed = [[CSAddressBook shared] clearAllContacts];
        [self.abLock unlock];
        [self addLog:[NSString stringWithFormat:@"clear 删除 %ld 条", (long)removed]];
        [self sendJSON:fd status:200 body:@{@"ok": @YES, @"removed": @(removed)}];
        return;
    }

    [self addLog:[NSString stringWithFormat:@"404 %@ %@", method, p]];
    [self sendJSON:fd status:404 body:@{@"ok": @NO, @"error": @"not found", @"path": p}];
}

#pragma mark - 生成相关

- (CSGenOptions *)genOptionsFromJSON:(NSDictionary *)json {
    CSGenOptions *o = [[CSGenOptions alloc] init];
    NSArray *regions = json[@"regions"];
    if ([regions isKindOfClass:[NSArray class]] && regions.count) {
        NSMutableArray *clean = [NSMutableArray array];
        for (id r in regions) {
            if ([r isKindOfClass:[NSString class]] && [r length] == 2) {
                [clean addObject:r];
            }
        }
        if (clean.count) o.regions = clean;
    }
    NSNumber *c = json[@"count"];
    if ([c isKindOfClass:[NSNumber class]]) {
        NSInteger v = [c integerValue];
        o.count = MAX(1, MIN(v, 2000));
    }
    o.perRegion = [json[@"per_region"] boolValue];
    o.withEmail = json[@"with_email"] ? [json[@"with_email"] boolValue] : YES;
    o.withCompany = json[@"with_company"] ? [json[@"with_company"] boolValue] : YES;
    o.withNote = json[@"with_note"] ? [json[@"with_note"] boolValue] : YES;
    NSString *note = json[@"note"];
    if ([note isKindOfClass:[NSString class]] && note.length) o.noteText = note;
    return o;
}

- (void)handleGenImport:(int)fd json:(NSDictionary *)json {
    if (![NSThread isMainThread]) {
        // 保证 UI 相关调用在主线程
    }
    CSGenOptions *opts = [self genOptionsFromJSON:json];
    NSInteger want = opts.count * (opts.perRegion ? (NSInteger)opts.regions.count : 1);
    [self addLog:[NSString stringWithFormat:@"gen/import %ld 条 (%@)",
                  (long)want, [opts.regions componentsJoinedByString:@","]]];

    NSDate *t0 = [NSDate date];
    NSArray<CSGenContact *> *list = [[CSContactGenerator shared] generate:opts];
    NSTimeInterval genSecs = -[t0 timeIntervalSinceNow];
    [self addLog:[NSString stringWithFormat:@"生成完成 %lu 条，耗时 %.3fs",
                  (unsigned long)list.count, genSecs]];

    if (list.count == 0) {
        [self sendJSON:fd status:200 body:@{
            @"ok": @NO,
            @"error": @"生成失败：号段库或姓名库未加载",
        }];
        return;
    }

    // 转成导入器需要的格式
    NSMutableArray *payload = [NSMutableArray arrayWithCapacity:list.count];
    for (CSGenContact *c in list) {
        [payload addObject:@{
            @"first": c.firstName ?: @"",
            @"last": c.lastName ?: @"",
            @"display": c.displayName ?: @"",
            @"phone": c.e164 ?: @"",
            @"phone_alt": @"",
            @"email": c.email ?: @"",
            @"company": c.company ?: @"",
            @"title": c.title ?: @"",
            @"note": c.note ?: @"",
        }];
    }

    BOOL skipDup = json[@"skip_duplicates"] ? [json[@"skip_duplicates"] boolValue] : YES;
    NSString *mode = json[@"mode"] ?: @"append";

    NSDate *t1 = [NSDate date];
    [self.abLock lock];
    NSInteger cleared = 0;
    if ([mode isEqualToString:@"replace"]) {
        cleared = [[CSAddressBook shared] clearAllContacts];
        [self addLog:[NSString stringWithFormat:@"replace：先清空 %ld 条", (long)cleared]];
    }
    CSImportResult *res = [[CSAddressBook shared] importContacts:payload skipDup:skipDup];
    [self.abLock unlock];
    NSTimeInterval writeSecs = -[t1 timeIntervalSinceNow];

    NSMutableDictionary *out = [[res dictionaryRepresentation] mutableCopy];
    out[@"ok"] = @(res.failed == 0);
    out[@"cleared"] = @(cleared);
    out[@"mode"] = mode;
    out[@"generated"] = @(list.count);
    out[@"gen_seconds"] = @(round(genSecs * 1000) / 1000.0);
    out[@"write_seconds"] = @(round(writeSecs * 1000) / 1000.0);
    out[@"total_contacts"] = @([[CSAddressBook shared] countContacts]);

    [self addLog:[NSString stringWithFormat:
                  @"gen/import 完成：生成 %lu / 写入 %ld / 跳过 %ld / 失败 %ld (生成 %.2fs, 写入 %.2fs)",
                  (unsigned long)list.count, (long)res.imported,
                  (long)res.skippedDuplicate, (long)res.failed,
                  genSecs, writeSecs]];
    [self sendJSON:fd status:200 body:out];
}

- (void)sendJSON:(int)fd status:(int)status body:(NSDictionary *)body {
    NSData *payload = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];
    if (!payload) payload = [@"{\"ok\":false}" dataUsingEncoding:NSUTF8StringEncoding];
    NSString *head = [NSString stringWithFormat:
        @"HTTP/1.1 %d %@\r\n"
         "Content-Type: application/json; charset=utf-8\r\n"
         "Content-Length: %lu\r\n"
         "Connection: close\r\n"
         "Access-Control-Allow-Origin: *\r\n"
         "\r\n",
        status,
        status == 200 ? @"OK" : (status == 404 ? @"Not Found" : @"Error"),
        (unsigned long)payload.length];
    NSData *headData = [head dataUsingEncoding:NSUTF8StringEncoding];
    ssize_t off = 0;
    const char *hp = headData.bytes;
    while (off < (ssize_t)headData.length) {
        ssize_t w = send(fd, hp + off, headData.length - (NSUInteger)off, 0);
        if (w <= 0) return;
        off += w;
    }
    off = 0;
    const char *bp = payload.bytes;
    while (off < (ssize_t)payload.length) {
        ssize_t w = send(fd, bp + off, payload.length - (NSUInteger)off, 0);
        if (w <= 0) return;
        off += w;
    }
}

@end
