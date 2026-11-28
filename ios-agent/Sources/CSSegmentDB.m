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
@property (nonatomic, strong) NSDictionary<NSString *, NSString *> *namesCn;
@property (nonatomic, strong) NSDictionary<NSString *, NSString *> *namesEn;
@property (nonatomic, strong) NSArray<NSString *> *hot;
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
    self.version = [root[@"v"] integerValue] ?: 4;

    // 国家名与热门（v4 起提供，缺失时优雅降级）
    id cn = root[@"cn"];
    self.namesCn = [cn isKindOfClass:[NSDictionary class]] ? cn : @{};
    id en = root[@"en"];
    self.namesEn = [en isKindOfClass:[NSDictionary class]] ? en : @{};
    id hot = root[@"hot"];
    self.hot = [hot isKindOfClass:[NSArray class]] ? hot : @[];

    self.sortedRegions = [[seg allKeys] sortedArrayUsingSelector:@selector(compare:)];
    self.loaded = YES;
    NSLog(@"[ContactStudio] 号段库 v%ld 已加载：%ld 国，%ld 个有中文名，%lu KB (%@)",
          (long)self.version, (long)seg.count, (long)self.namesCn.count,
          (unsigned long)(data.length / 1024), [used lastPathComponent]);
    return YES;
}

- (NSArray<NSString *> *)allRegions {
    return self.sortedRegions ?: @[];
}

- (NSDictionary<NSString *, NSString *> *)countryNames {
    if (!self.loaded) [self load];
    return self.namesCn ?: @{};
}

- (NSDictionary<NSString *, NSString *> *)countryNamesEn {
    if (!self.loaded) [self load];
    return self.namesEn ?: @{};
}

- (NSArray<NSString *> *)hotRegions {
    if (!self.loaded) [self load];
    return self.hot ?: @[];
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
    if (![node isKindOfClass:[NSDictionary class]]) return @"";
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
    // 按数据里的真实长度与首位规则校验。
    //
    // 之前这里硬编码「长度 7..15、首位非 0」，把两个国家的号码全过滤掉了：
    //   · CK（库克群岛）：真实号长 5 位   → 被长度下限拒绝
    //   · CG（刚果）：9 位但以 0 开头     → 被首位规则拒绝
    // 于是生成结果为空，报「号段库或姓名库未加载」。长度数据现在由
    // segments.json 的 len / z 字段提供（来自 libphonenumber）。
    NSDictionary *info = self.segments[region];
    if (!info) return nil;

    NSArray<NSNumber *> *allowedLens = info[@"len"];
    BOOL allowLeadingZero = [info[@"z"] integerValue] != 0;

    for (int i = 0; i < 80; i++) {
        NSString *s = [self sampleNationalForRegion:region];
        if (!s.length) continue;

        // 长度必须在允许集合内
        if (allowedLens.count) {
            BOOL hit = NO;
            for (NSNumber *n in allowedLens) {
                if ((NSUInteger)[n integerValue] == s.length) { hit = YES; break; }
            }
            if (!hit) continue;
        }

        // 首位 0 只有该国家确实允许时才接受
        if (!allowLeadingZero && [s hasPrefix:@"0"]) continue;

        // 剔除全同数字（如 0000000），这类不是有效号码形态
        NSMutableSet *uniq = [NSMutableSet set];
        for (NSUInteger k = 0; k < s.length; k++) {
            [uniq addObject:[s substringWithRange:NSMakeRange(k, 1)]];
        }
        if (uniq.count < 2) continue;

        return s;
    }
    return nil;
}

@end
