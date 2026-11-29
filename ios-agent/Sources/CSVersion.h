//
//  CSVersion.h
//  版本信息（集中管理，避免多处硬编码）
//
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// 语义版本号
extern NSString * const CSAppVersion;
/// 构建号
extern NSString * const CSAppBuild;
/// 完整标识，如 "v1.3 (3)"
extern NSString * const CSAppVersionFull;
/// 编译时间
extern NSString * const CSBuildDate;

NS_ASSUME_NONNULL_END
