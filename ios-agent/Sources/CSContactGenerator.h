//
//  CSContactGenerator.h
//  设备端联系人生成器
//
//  数据全部来自 bundle 内的 names.json / segments.json，
//  姓名、邮箱、公司名一律随机组合，不复用固定模板。
//
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@class CSSegmentDB;

@interface CSGenOptions : NSObject
@property (nonatomic, strong) NSArray<NSString *> *regions;
@property (nonatomic, assign) NSInteger count;
@property (nonatomic, assign) BOOL perRegion;      // YES: 每国各生成；NO: 总数均分
@property (nonatomic, assign) BOOL withEmail;
@property (nonatomic, assign) BOOL withCompany;
@property (nonatomic, assign) BOOL withNote;
@property (nonatomic, copy) NSString *noteText;
@end

@interface CSGenContact : NSObject
@property (nonatomic, copy) NSString *firstName;
@property (nonatomic, copy) NSString *lastName;
@property (nonatomic, copy) NSString *displayName;
@property (nonatomic, copy) NSString *region;
@property (nonatomic, copy) NSString *countryCode;   // "+86"
@property (nonatomic, copy) NSString *national;      // 格式化后的国内号
@property (nonatomic, copy) NSString *e164;          // "+8613800138000"
@property (nonatomic, copy) NSString *email;
@property (nonatomic, copy) NSString *company;
@property (nonatomic, copy) NSString *title;
@property (nonatomic, copy) NSString *note;
- (NSDictionary *)dictionaryRepresentation;
@end

@interface CSContactGenerator : NSObject

+ (instancetype)shared;

/// 加载 names.json
- (BOOL)loadWithError:(NSError **)error;
@property (nonatomic, readonly) BOOL loaded;
@property (nonatomic, readonly) NSInteger languageCount;
@property (nonatomic, readonly) NSInteger emailComboCount;
@property (nonatomic, readonly) NSInteger companyComboCount;

/// 生成一大批联系人
- (NSArray<CSGenContact *> *)generate:(CSGenOptions *)opts;

/// 支持的语种（供调试）
- (NSArray<NSString *> *)allLanguages;

@end

NS_ASSUME_NONNULL_END
