//
//  CSSegmentDB.m
//  号段库 + AST 采样器
//

#import "CSSegmentDB.h"

@interface CSSegmentDB ()
@property (nonatomic, assign) BOOL loaded;
@property (nonatomic, assign) NSInteger version;
@property (nonatomic, strong) NSDictionary<NSString *, NSDictionary *> *segments;
@property (nonatomic, strong) NSArray<NSString *> *sortedRegions;
@end

@implementation CSSegmentDB

+ (instancetype)shared {
    static CSSegmentDB *inst;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ inst = [[CSSegmentDB alloc] init]; });
    return inst;
}

- (NSInteger)countryCount {
    return (NSInteger)self.segments.count;
}

#pragma mark - 加载

- (BOOL)load {
    if (self.loaded) return YES;

    // 优先从 bundle；开发期也支持从 Documents 热更新
    NSArray<NSString *> *paths = @[
        [[NSBundle mainBundle] pathForResource:@"segments" ofType:@"json"] ?: @"",
        [@"/var/mobile/Documents/segments.json" copy],
    ];
    NSData *data = nil;
    NSString *used = nil;
    for (NSString *p in paths) {
        if (p.length == 0) continue;
        if (![[NSFileManager defaultManager] fileExistsAtPath:p]) continue;
        data = [NSData dataWithContentsOfFile:p];
        if (data.length > 0) { used = p; break; }
    }
    if (!data) {
        NSLog(@"[ContactStudio] segments.json 未找到");
        return NO;
    }

    NSError *err = nil;
    id obj = [NSJSONSerialization JSONObjectWithData:data options:0 error:&err];
    if (![obj isKindOfClass:[NSDictionary class]]) {
        NSLog(@"[ContactStudio] segments.json 解析失败: %@", err);
        return NO;
    }
    NSDictionary *root = obj;
    NSDictionary *seg = root[@"seg"];
    if (![seg isKindOfClass:[NSDictionary class]]) {
        NSLog(@"[ContactStudio] segments.json 缺少 seg 字段");
        return NO;
    }
    self.segments = seg;
    self.version = [root[@"v"] integerValue] ?: 2;
    self.sortedRegions = [[seg allKeys] sortedArrayUsingSelector:@selector(compare:)];
    self.loaded = YES;
    NSLog(@"[ContactStudio] 号段库已加载：%ld 国，%lu KB (%@)",
          (long)seg.count, (unsigned long)(data.length / 1024),
          [used lastPathComponent]);
    return YES;
}

- (NSArray<NSString *> *)allRegions {
    return self.sortedRegions ?: @[];
}

- (NSInteger)countryCodeForRegion:(NSString *)region {
    NSDictionary *info = self.segments[region];
    if (!info) return 0;
    return [info[@"cc"] integerValue];
}

#pragma mark - AST 采样（与 Python 版逐行对应）

/// 返回 0..n-1 的均匀随机数
static NSUInteger CSRand(NSUInteger n) {
    if (n == 0) return 0;
    return (NSUInteger)arc4random_uniform((uint32_t)n);
}

/// 递归采样。node 是 JSON 解析出来的字典/数组。
- (NSString *)sampleNode:(id)node {
    if (![node isKindOfClass:[NSDictionary class]]) return @@"";
    NSDictionary *d = node;
    NSString *t = d[@"t"];

    // c: 字面字符
    if ([t isEqualToString:@"c"]) {
        id v = d[@"v"];
        return [v isKindOfClass:[NSString class]] ? v : @"";
    }

    // d: 任意数字
    if ([t isEqualToString:@"d"]) {
        return [NSString stringWithFormat:@"%lu", (unsigned long)CSRand(10)];
    }

    // g: 区间集合 [[lo,hi],...]
    if ([t isEqualToString:@"g"]) {
        NSArray *spans = d[@"v"];
        if (![spans isKindOfClass:[NSArray class]] || spans.count == 0) {
            return [NSString stringWithFormat:@"%lu", (unsigned long)CSRand(10)];
        }
        // 按区间宽度加权
        NSUInteger total = 0;
        for (NSArray *s in spans) {
            if (s.count < 2) continue;
            NSInteger lo = [s[0] integerValue];
            NSInteger hi = [s[1] integerValue];
            if (hi >= lo) total += (NSUInteger)(hi - lo + 1);
        }
        if (total == 0) {
            return [NSString stringWithFormat:@"%lu", (unsigned long)CSRand(10)];
        }
        NSUInteger r = CSRand(total);
        for (NSArray *s in spans) {
            if (s.count < 2) continue;
            NSInteger lo = [s[0] integerValue];
            NSInteger hi = [s[1] integerValue];
            if (hi < lo) continue;
            NSUInteger w = (NSUInteger)(hi - lo + 1);
            if (r < w) {
                return [NSString stringWithFormat:@"%ld", (long)(lo + (NSInteger)r)];
            }
            r -= w;
        }
        NSArray *last = [spans lastObject];
        NSInteger lo = [last[0] integerValue];
        NSInteger hi = [last[1] integerValue];
        return [NSString stringWithFormat:@"%ld", (long)(lo + (NSInteger)CSRand((NSUInteger)(hi - lo + 1)))];
    }

    // r: 重复 {"a":lo,"b":hi,"s":node}
    if ([t isEqualToString:@"r"]) {
        NSInteger a = [d[@"a"] integerValue];
        NSInteger b = [d[@"b"] integerValue];
        if (b < a) b = a;
        NSInteger n = a + (NSInteger)CSRand((NSUInteger)(b - a + 1));
        id sub = d[@"s"];
        NSMutableString *out = [NSMutableString stringWithCapacity:(NSUInteger)MAX(0, n)];
        for (NSInteger i = 0; i < n; i++) {
            [out appendString:[self sampleNode:sub]];
        }
        return out;
    }

    // q: 连接
    if ([t isEqualToString:@"q"]) {
        NSArray *v = d[@"v"];
        if (![v isKindOfClass:[NSArray class]]) return @"";
        NSMutableString *out = [NSMutableString string];
        for (id sub in v) {
            [out appendString:[self sampleNode:sub]];
        }
        return out;
    }

    // o: 择一
    if ([t isEqualToString:@"o"]) {
        NSArray *v = d[@"v"];
        if (![v isKindOfClass:[NSArray class]] || v.count == 0) return @"";
        id pick = v[CSRand(v.count)];
        return [self sampleNode:pick];
    }

    return @"";
}

- (NSString *)sampleNationalForRegion:(NSString *)region {
    if (!self.loaded) {
        if (![self load]) return nil;
    }
    NSDictionary *info = self.segments[region];
    if (!info) return nil;
    id ast = info[@"a"];
    if (!ast) return nil;
    NSString *s = [self sampleNode:ast];
    return s.length ? s : nil;
}

- (NSString *)sampleValidNationalForRegion:(NSString *)region {
    // 采样 60 次内取出一个「像样」的号码：
    //   · 长度 7..15
    //   · 首位非 0（除非该国家确实以 0 开头，如 BJ/CG）
    // 完整校验需要 libphonenumber 元数据（4 MB），这里做轻量兜底；
    // AST 本身来自官方正则，所以构造出来的号码天然落在真实号段内。
    NSDictionary *info = self.segments[region];
    BOOL allowLeadingZero = info[@"z"] != nil;

    for (int i = 0; i < 60; i++) {
        NSString *s = [self sampleNationalForRegion:region];
        if (!s) continue;
        if (s.length < 7 || s.length > 15) continue;
        if (!allowLeadingZero && [s hasPrefix:@"0"]) continue;
        // 不能全同数字（极端情况，如 0000000）
        NSMutableSet *uniq = [NSMutableSet set];
        for (NSUInteger k = 0; k < s.length; k++) {
            [uniq addObject:[s substringWithRange:NSMakeRange(k, 1)]];
        }
        if (uniq.count < 3) continue;
        return s;
    }
    return nil;
}

@end
