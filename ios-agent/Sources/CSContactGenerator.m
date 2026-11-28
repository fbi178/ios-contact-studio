//
//  CSContactGenerator.m
//  设备端联系人生成器
//

#import "CSContactGenerator.h"
#import "CSSegmentDB.h"

#pragma mark - 选项

@implementation CSGenOptions
- (instancetype)init {
    if (self = [super init]) {
        _regions = @[@"CN"];
        _count = 50;
        _perRegion = NO;
        _withEmail = YES;
        _withCompany = YES;
        _withNote = YES;
        _noteText = @"iOS 通讯录工具生成";
    }
    return self;
}
@end

#pragma mark - 联系人

@implementation CSGenContact
- (NSDictionary *)dictionaryRepresentation {
    return @{
        @"first": self.firstName ?: @"",
        @"last": self.lastName ?: @"",
        @"display": self.displayName ?: @"",
        @"region": self.region ?: @"",
        @"country_code": self.countryCode ?: @"",
        @"national": self.national ?: @"",
        @"e164": self.e164 ?: @"",
        @"email": self.email ?: @"",
        @"company": self.company ?: @"",
        @"title": self.title ?: @"",
        @"note": self.note ?: @"",
    };
}
@end

#pragma mark - 生成器

@interface CSContactGenerator ()
@property (nonatomic, assign) BOOL loaded;
@property (nonatomic, strong) NSDictionary *pools;        // lang -> {g:[], f:[]}
@property (nonatomic, strong) NSDictionary *regionLang;   // region -> lang
@property (nonatomic, strong) NSDictionary *emailCfg;
@property (nonatomic, strong) NSDictionary *companyCfg;
@property (nonatomic, strong) NSArray<NSString *> *titles;
@end

@implementation CSContactGenerator

+ (instancetype)shared {
    static CSContactGenerator *inst;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ inst = [[CSContactGenerator alloc] init]; });
    return inst;
}

#pragma mark - 加载

- (BOOL)loadWithError:(NSError **)error {
    if (self.loaded) return YES;

    NSArray *paths = @[
        [[NSBundle mainBundle] pathForResource:@"names" ofType:@"json"] ?: @"",
        @"/var/mobile/Documents/names.json",
    ];
    NSData *data = nil;
    for (NSString *p in paths) {
        if (p.length == 0) continue;
        if (![[NSFileManager defaultManager] fileExistsAtPath:p]) continue;
        data = [NSData dataWithContentsOfFile:p];
        if (data.length) break;
    }
    if (!data) {
        if (error) {
            *error = [NSError errorWithDomain:@"CSGen" code:1 userInfo:@{
                NSLocalizedDescriptionKey: @"names.json 未找到"}];
        }
        return NO;
    }

    NSError *e = nil;
    id obj = [NSJSONSerialization JSONObjectWithData:data options:0 error:&e];
    if (![obj isKindOfClass:[NSDictionary class]]) {
        if (error) *error = e ?: [NSError errorWithDomain:@"CSGen" code:2 userInfo:@{
            NSLocalizedDescriptionKey: @"names.json 解析失败"}];
        return NO;
    }
    NSDictionary *root = obj;
    self.pools = root[@"pools"] ?: @{};
    self.regionLang = root[@"regionLang"] ?: @{};
    self.emailCfg = root[@"email"] ?: @{};
    self.companyCfg = root[@"company"] ?: @{};
    self.titles = root[@"titles"] ?: @[@"Manager"];
    self.loaded = self.pools.count > 0;
    NSLog(@"[ContactStudio] 姓名库已加载：%lu 语种，%lu KB",
          (unsigned long)self.pools.count, (unsigned long)(data.length / 1024));
    return self.loaded;
}

- (NSInteger)languageCount { return (NSInteger)self.pools.count; }

- (NSInteger)emailComboCount {
    NSArray *g = self.emailCfg[@"g"];
    NSArray *f = self.emailCfg[@"f"];
    return (NSInteger)(g.count * f.count);
}

- (NSInteger)companyComboCount {
    NSArray *b = self.companyCfg[@"brand"];
    NSArray *i = self.companyCfg[@"industry"];
    return (NSInteger)(b.count * i.count);
}

- (NSArray<NSString *> *)allLanguages {
    return [[self.pools allKeys] sortedArrayUsingSelector:@selector(compare:)];
}

#pragma mark - 随机工具

static id CSRandomPick(NSArray *arr) {
    if (![arr isKindOfClass:[NSArray class]] || arr.count == 0) return nil;
    return arr[arc4random_uniform((uint32_t)arr.count)];
}

static NSInteger CSRandomInt(NSInteger lo, NSInteger hi) {
    if (hi <= lo) return lo;
    return lo + (NSInteger)arc4random_uniform((uint32_t)(hi - lo + 1));
}

#pragma mark - 姓名

- (NSString *)langForRegion:(NSString *)region {
    NSString *l = self.regionLang[region];
    if (l && self.pools[l]) return l;
    return @"en";
}

/// 中日韩阿泰等语言的书写顺序（姓在前）
- (BOOL)isFamilyNameFirst:(NSString *)lang {
    static NSSet *s;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        s = [NSSet setWithArray:@[@"zh", @"ja", @"ko", @"hu", @"vi", @"mn", @"my", @"km"]];
    });
    return [s containsObject:lang];
}

- (NSArray<NSString *> *)namesForRegion:(NSString *)region {
    NSString *lang = [self langForRegion:region];
    NSDictionary *pool = self.pools[lang];
    if (!pool) pool = self.pools[@"en"];
    if (!pool) return nil;

    NSString *first = CSRandomPick(pool[@"g"]);
    NSString *last = CSRandomPick(pool[@"f"]);
    if (!first || !last) return nil;

    NSString *display;
    if ([self isFamilyNameFirst:lang]) {
        display = [NSString stringWithFormat:@"%@%@", last, first];
    } else {
        display = [NSString stringWithFormat:@"%@ %@", first, last];
    }
    return @[first, last, display];
}

#pragma mark - 邮箱

- (NSString *)makeEmail {
    NSArray *g = self.emailCfg[@"g"];
    NSArray *f = self.emailCfg[@"f"];
    NSArray *domains = self.emailCfg[@"domains"];
    if (!g.count || !f.count || !domains.count) return @"";

    NSString *given = CSRandomPick(g);
    NSString *family = CSRandomPick(f);

    // 形态分布贴近真实用户
    NSInteger style = CSRandomInt(0, 99);
    NSString *base;
    NSArray *seps = @[@".", @"_", @"", @".", @"_"];
    NSString *sep = CSRandomPick(seps);

    if (style < 12) {
        // 首字母 + 姓：jsmith / j.smith
        NSString *initial = [given substringToIndex:1];
        base = [NSString stringWithFormat:@"%@%@%@", initial,
                (CSRandomInt(0, 1) ? @"." : @""), family];
    } else if (style < 32) {
        // 姓 + 名
        base = [NSString stringWithFormat:@"%@%@%@", family, sep, given];
    } else {
        base = [NSString stringWithFormat:@"%@%@%@", given, sep, family];
    }

    // 60% 带数字后缀
    if (CSRandomInt(0, 99) < 60) {
        NSInteger kind = CSRandomInt(0, 99);
        NSString *suffix;
        if (kind < 40) {
            suffix = [NSString stringWithFormat:@"%ld", (long)CSRandomInt(1, 99)];
        } else if (kind < 65) {
            suffix = [NSString stringWithFormat:@"%ld", (long)CSRandomInt(1960, 2010)];
        } else if (kind < 85) {
            suffix = [NSString stringWithFormat:@"%ld", (long)CSRandomInt(100, 9999)];
        } else {
            suffix = [NSString stringWithFormat:@"%ld", (long)CSRandomInt(1, 999)];
        }
        base = [base stringByAppendingString:suffix];
    }

    // 注意 "%@%@" 中间必须有一个字面 @ 作为邮箱分隔符，写成 "%@@%@" 才对：
    // 第一个 %@ 是 base，中间 @ 是字面字符，第二个 %@ 是域名
    return [NSString stringWithFormat:@"%@@%@", base, CSRandomPick(domains)];
}

#pragma mark - 公司

- (NSString *)makeCompany {
    NSArray *b = self.companyCfg[@"brand"];
    NSArray *i = self.companyCfg[@"industry"];
    NSArray *s = self.companyCfg[@"suffix"];
    NSArray *p = self.companyCfg[@"place"];
    if (!b.count || !i.count) return @"";

    NSString *brand = CSRandomPick(b);
    NSString *ind = CSRandomPick(i);
    NSString *suf = CSRandomPick(s);
    NSString *place = CSRandomPick(p);

    // 五种结构，贴近真实企业命名
    //  1. 品牌 + 行业            40%   Apex Solutions
    //  2. 品牌 + 行业 + 后缀      20%   Apex Solutions Inc.
    //  3. 品牌 + 后缀            15%   Apex Group
    //  4. 地名 + 品牌 + 行业      15%   North Apex Solutions
    //  5. 品牌 + 地名            10%   Apex North
    NSInteger r = CSRandomInt(0, 99);
    if (r < 40) {
        return [NSString stringWithFormat:@"%@ %@", brand, ind];
    }
    if (r < 60) {
        return suf ? [NSString stringWithFormat:@"%@ %@ %@", brand, ind, suf]
                   : [NSString stringWithFormat:@"%@ %@", brand, ind];
    }
    if (r < 75) {
        return suf ? [NSString stringWithFormat:@"%@ %@", brand, suf]
                   : [NSString stringWithFormat:@"%@ %@", brand, ind];
    }
    if (r < 90) {
        return place ? [NSString stringWithFormat:@"%@ %@ %@", place, brand, ind]
                     : [NSString stringWithFormat:@"%@ %@", brand, ind];
    }
    return place ? [NSString stringWithFormat:@"%@ %@", brand, place]
                 : [NSString stringWithFormat:@"%@ %@", brand, ind];
}

#pragma mark - 号码格式化

/// 按长度自适应分组。各国号长差异很大（CK 5 位、CN 11 位），
/// 不能只用一种格式，否则短号会被拆错。
- (NSString *)formatNational:(NSString *)digits {
    NSUInteger n = digits.length;
    if (n <= 5) {
        return digits;   // 太短不分组，如库克群岛 5 位
    }
    if (n == 6) {
        return [NSString stringWithFormat:@"%@ %@",
                [digits substringWithRange:NSMakeRange(0, 3)],
                [digits substringWithRange:NSMakeRange(3, 3)]];
    }
    if (n == 7) {
        return [NSString stringWithFormat:@"%@ %@",
                [digits substringWithRange:NSMakeRange(0, 3)],
                [digits substringWithRange:NSMakeRange(3, 4)]];
    }
    if (n == 8) {
        return [NSString stringWithFormat:@"%@ %@",
                [digits substringWithRange:NSMakeRange(0, 4)],
                [digits substringWithRange:NSMakeRange(4, 4)]];
    }
    if (n == 9) {
        return [NSString stringWithFormat:@"%@ %@ %@",
                [digits substringWithRange:NSMakeRange(0, 3)],
                [digits substringWithRange:NSMakeRange(3, 3)],
                [digits substringWithRange:NSMakeRange(6, 3)]];
    }
    if (n == 10) {
        return [NSString stringWithFormat:@"%@ %@ %@",
                [digits substringWithRange:NSMakeRange(0, 3)],
                [digits substringWithRange:NSMakeRange(3, 3)],
                [digits substringWithRange:NSMakeRange(6, 4)]];
    }
    if (n == 11) {
        return [NSString stringWithFormat:@"%@ %@ %@",
                [digits substringWithRange:NSMakeRange(0, 3)],
                [digits substringWithRange:NSMakeRange(3, 4)],
                [digits substringWithRange:NSMakeRange(7, 4)]];
    }
    // 12 位以上：前 4 位 + 其余
    return [NSString stringWithFormat:@"%@ %@",
            [digits substringToIndex:4],
            [digits substringFromIndex:4]];
}

#pragma mark - 生成

- (NSArray<CSGenContact *> *)generate:(CSGenOptions *)opts {
    if (!self.loaded) {
        NSError *e = nil;
        if (![self loadWithError:&e]) return @[];
    }

    NSArray *regions = opts.regions.count ? opts.regions : @[@"CN"];
    CSSegmentDB *seg = [CSSegmentDB shared];
    if (!seg.loaded) [seg load];

    // 数量分配
    NSMutableArray<NSArray *> *plan = [NSMutableArray array];  // [region, count]
    NSInteger total = MAX(0, opts.count);
    if (opts.perRegion) {
        for (NSString *r in regions) {
            [plan addObject:@[r, @(total)]];
        }
    } else {
        NSInteger per = total / (NSInteger)regions.count;
        NSInteger rem = total % (NSInteger)regions.count;
        for (NSUInteger i = 0; i < regions.count; i++) {
            NSInteger n = per + ((NSInteger)i < rem ? 1 : 0);
            [plan addObject:@[regions[i], @(n)]];
        }
    }

    NSMutableArray<CSGenContact *> *out = [NSMutableArray array];
    NSMutableSet<NSString *> *seenPhones = [NSMutableSet set];

    for (NSArray *pair in plan) {
        NSString *region = pair[0];
        NSInteger want = [pair[1] integerValue];
        NSInteger made = 0;
        NSInteger attempts = 0;
        NSInteger maxAttempts = MAX(60, want * 40);

        while (made < want && attempts < maxAttempts) {
            attempts++;

            NSString *national = [seg sampleValidNationalForRegion:region];
            if (!national) continue;

            NSInteger cc = [seg countryCodeForRegion:region];
            if (cc <= 0) continue;
            NSString *e164 = [NSString stringWithFormat:@"+%ld%@", (long)cc, national];

            if ([seenPhones containsObject:e164]) continue;

            NSArray *names = [self namesForRegion:region];
            if (!names) continue;

            [seenPhones addObject:e164];

            CSGenContact *c = [[CSGenContact alloc] init];
            c.firstName = names[0];
            c.lastName = names[1];
            c.displayName = names[2];
            c.region = region;
            c.countryCode = [NSString stringWithFormat:@"+%ld", (long)cc];
            c.national = [self formatNational:national];
            c.e164 = e164;
            c.email = opts.withEmail ? [self makeEmail] : @"";
            c.company = opts.withCompany ? [self makeCompany] : @"";
            c.title = opts.withCompany ? (CSRandomPick(self.titles) ?: @"") : @"";
            c.note = opts.withNote ? (opts.noteText ?: @"") : @"";
            [out addObject:c];
            made++;
        }
    }

    return out;
}

@end
