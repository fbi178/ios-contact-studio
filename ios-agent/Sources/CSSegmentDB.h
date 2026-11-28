//
//  CSSegmentDB.h
//  号段库 + AST 采样器
//
//  数据来源：libphonenumber 9.0.44 的 mobile 正则，编译成 AST 后
//  打包成 segments.json（约 167 KB，244 国）。
//
//  为什么不移植完整的正则引擎：AST 只需要 5 种节点，采样逻辑 100 行内，
//  而完整正则引擎要处理回溯、锚点、断言等，风险与体积都大得多。
//
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@interface CSSegmentDB : NSObject

+ (instancetype)shared;

/// 从 bundle 加载 segments.json，失败时返回 NO
- (BOOL)load;

/// 是否已加载
@property (nonatomic, readonly) BOOL loaded;
@property (nonatomic, readonly) NSInteger countryCount;
@property (nonatomic, readonly) NSInteger version;

/// 全部地区码（已排序）
- (NSArray<NSString *> *)allRegions;

/// 地区中英文名映射：region -> "中国"
- (NSDictionary<NSString *, NSString *> *)countryNames;

/// 地区英文名映射：region -> "China"
- (NSDictionary<NSString *, NSString *> *)countryNamesEn;

/// 热门地区（一键生成用，与 PC 端一致）
- (NSArray<NSString *> *)hotRegions;

/// 某地区的国际区号，如 CN -> 86
- (NSInteger)countryCodeForRegion:(NSString *)region;

/// 按 AST 采样一个国内号码（纯数字，不含区号）
- (nullable NSString *)sampleNationalForRegion:(NSString *)region;

/// 采样并校验：带区号、长度合理的国内号码
/// 用内置的轻量校验（长度 + 首位非零）兜底，
/// 不做 libphonenumber 全量校验（那需要 4MB 元数据）
- (nullable NSString *)sampleValidNationalForRegion:(NSString *)region;

@end

NS_ASSUME_NONNULL_END
