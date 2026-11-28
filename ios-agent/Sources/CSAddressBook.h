//
//  CSAddressBook.h
//  通讯录读写核心（AddressBook.framework）
//
#import <Foundation/Foundation.h>
#import <AddressBook/AddressBook.h>

NS_ASSUME_NONNULL_BEGIN

@interface CSImportResult : NSObject
@property (nonatomic, assign) NSInteger total;
@property (nonatomic, assign) NSInteger imported;
@property (nonatomic, assign) NSInteger skippedDuplicate;
@property (nonatomic, assign) NSInteger failed;
@property (nonatomic, strong) NSMutableArray<NSString *> *errors;
- (NSDictionary *)dictionaryRepresentation;
@end

@interface CSAddressBook : NSObject

+ (instancetype)shared;

/// 请求/检查通讯录授权。TrollStore + entitlements 下通常直接为 authorized。
- (BOOL)ensureAuthorizedWithError:(NSError **)error;

/// 设备上现有联系人数量
- (NSInteger)countContacts;

/// 返回所有已有电话号码的归一化集合（用于去重）
- (NSSet<NSString *> *)existingPhoneKeys;

/// 返回所有已有姓名（归一化）集合
- (NSSet<NSString *> *)existingNameKeys;

/// 导出全部联系人为简化字典数组
- (NSArray<NSDictionary *> *)exportAllContacts;

/// 批量导入。contacts: [{first,last,display,phone,phone_alt,email,company,title,note}]
- (CSImportResult *)importContacts:(NSArray<NSDictionary *> *)contacts
                        skipDup:(BOOL)skipDup;

/// 清空全部联系人
- (NSInteger)clearAllContacts;

/// 删除指定 recordID
- (NSInteger)removeRecordIDs:(NSArray<NSNumber *> *)ids;

@end

NS_ASSUME_NONNULL_END
