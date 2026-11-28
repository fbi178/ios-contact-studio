//
//  CSAddressBook.m
//  通讯录读写核心
//
//  所有写入走 ABAddressBookAddRecord / ABAddressBookSave，
//  由 addressbookd 自己落盘，不会与内存状态冲突。
//

#import "CSAddressBook.h"

@implementation CSImportResult
- (instancetype)init {
    if (self = [super init]) {
        _errors = [NSMutableArray array];
    }
    return self;
}
- (NSDictionary *)dictionaryRepresentation {
    return @{
        @"total": @(self.total),
        @"imported": @(self.imported),
        @"skipped_duplicate": @(self.skippedDuplicate),
        @"failed": @(self.failed),
        @"errors": [self.errors copy] ?: @[],
    };
}
@end


static NSString *CSNormalizePhone(NSString *raw) {
    if (!raw.length) return @"";
    NSMutableString *out = [NSMutableString string];
    NSString *trimmed = [raw stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if ([trimmed hasPrefix:@"+"]) {
        trimmed = [trimmed substringFromIndex:1];
    }
    for (NSUInteger i = 0; i < trimmed.length; i++) {
        unichar c = [trimmed characterAtIndex:i];
        if (c >= '0' && c <= '9') {
            [out appendFormat:@"%C", c];
        }
    }
    if ([out hasPrefix:@"00"]) {
        return [out substringFromIndex:2];
    }
    return out;
}

static NSSet<NSString *> *CSPhoneKeys(NSString *raw) {
    NSString *d = CSNormalizePhone(raw);
    if (!d.length) return [NSSet set];
    NSMutableSet *s = [NSMutableSet setWithObject:d];
    // 兼容 +86 / 86 / 0 前缀 / 纯国内号
    if (d.length >= 11) {
        [s addObject:[d substringFromIndex:d.length - 11]];
    }
    if (d.length > 11 && [d hasPrefix:@"86"]) {
        [s addObject:[d substringFromIndex:2]];
    }
    NSMutableSet *clean = [NSMutableSet set];
    for (NSString *k in s) {
        if (k.length >= 7) [clean addObject:k];
    }
    return clean;
}

static NSString *CSNormalizeName(NSString *name) {
    if (!name.length) return @"";
    NSMutableString *out = [NSMutableString string];
    NSString *lower = [name lowercaseString];
    for (NSUInteger i = 0; i < lower.length; i++) {
        unichar c = [lower characterAtIndex:i];
        if (c == ' ' || c == '\t' || c == '.' || c == '-' || c == '_' || c == 0x00B7) continue;
        [out appendFormat:@"%C", c];
    }
    return out;
}


@implementation CSAddressBook

+ (instancetype)shared {
    static CSAddressBook *inst;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[CSAddressBook alloc] init];
    });
    return inst;
}

#pragma mark - 授权

- (BOOL)ensureAuthorizedWithError:(NSError **)error {
    if (&ABAddressBookGetAuthorizationStatus != NULL) {
        ABAuthorizationStatus st = ABAddressBookGetAuthorizationStatus();
        if (st == kABAuthorizationStatusAuthorized) {
            return YES;
        }
        if (st == kABAuthorizationStatusNotDetermined) {
            __block BOOL granted = NO;
            ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
            if (ab) {
                dispatch_semaphore_t sem = dispatch_semaphore_create(0);
                ABAddressBookRequestAccessWithCompletion(ab, ^(bool ok, CFErrorRef err) {
                    granted = ok;
                    dispatch_semaphore_signal(sem);
                });
                dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 20LL * NSEC_PER_SEC));
                CFRelease(ab);
                if (granted) return YES;
            }
        }
    }
    // TrollStore 持有 platform-application + TCC 私有权时，直接放行
    ABAddressBookRef probe = ABAddressBookCreateWithOptions(NULL, NULL);
    if (probe) {
        CFRelease(probe);
        return YES;
    }
    if (error) {
        *error = [NSError errorWithDomain:@"CSAddressBook" code:1
                                 userInfo:@{NSLocalizedDescriptionKey: @"通讯录授权失败"}];
    }
    return NO;
}

#pragma mark - 读取

- (NSInteger)countContacts {
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return 0;
    CFArrayRef people = ABAddressBookCopyArrayOfAllPeople(ab);
    NSInteger n = people ? (NSInteger)CFArrayGetCount(people) : 0;
    if (people) CFRelease(people);
    CFRelease(ab);
    return n;
}

- (NSSet<NSString *> *)existingPhoneKeys {
    NSMutableSet *keys = [NSMutableSet set];
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return keys;
    CFArrayRef people = ABAddressBookCopyArrayOfAllPeople(ab);
    if (people) {
        CFIndex n = CFArrayGetCount(people);
        for (CFIndex i = 0; i < n; i++) {
            ABRecordRef p = CFArrayGetValueAtIndex(people, i);
            ABMultiValueRef tels = ABRecordCopyValue(p, kABPersonPhoneProperty);
            if (tels) {
                CFIndex m = ABMultiValueGetCount(tels);
                for (CFIndex j = 0; j < m; j++) {
                    NSString *v = (__bridge_transfer NSString *)ABMultiValueCopyValueAtIndex(tels, j);
                    if (v) [keys unionSet:CSPhoneKeys(v)];
                }
                CFRelease(tels);
            }
        }
        CFRelease(people);
    }
    CFRelease(ab);
    return keys;
}

- (NSSet<NSString *> *)existingNameKeys {
    NSMutableSet *keys = [NSMutableSet set];
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return keys;
    CFArrayRef people = ABAddressBookCopyArrayOfAllPeople(ab);
    if (people) {
        CFIndex n = CFArrayGetCount(people);
        for (CFIndex i = 0; i < n; i++) {
            ABRecordRef p = CFArrayGetValueAtIndex(people, i);
            NSString *first = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonFirstNameProperty);
            NSString *last = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonLastNameProperty);
            NSString *org = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonOrganizationProperty);
            NSArray *cands = @[
                [NSString stringWithFormat:@"%@%@", last ?: @"", first ?: @""],
                [NSString stringWithFormat:@"%@ %@", first ?: @"", last ?: @""],
                org ?: @"",
            ];
            for (NSString *c in cands) {
                NSString *k = CSNormalizeName(c);
                if (k.length) [keys addObject:k];
            }
        }
        CFRelease(people);
    }
    CFRelease(ab);
    return keys;
}

- (NSArray<NSDictionary *> *)exportAllContacts {
    NSMutableArray *out = [NSMutableArray array];
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return out;
    CFArrayRef people = ABAddressBookCopyArrayOfAllPeople(ab);
    if (people) {
        CFIndex n = CFArrayGetCount(people);
        for (CFIndex i = 0; i < n; i++) {
            ABRecordRef p = CFArrayGetValueAtIndex(people, i);
            NSString *first = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonFirstNameProperty) ?: @"";
            NSString *last = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonLastNameProperty) ?: @"";
            NSString *org = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonOrganizationProperty) ?: @"";
            NSString *note = (__bridge_transfer NSString *)ABRecordCopyValue(p, kABPersonNoteProperty) ?: @"";
            NSMutableArray *tels = [NSMutableArray array];
            ABMultiValueRef mv = ABRecordCopyValue(p, kABPersonPhoneProperty);
            if (mv) {
                CFIndex m = ABMultiValueGetCount(mv);
                for (CFIndex j = 0; j < m; j++) {
                    NSString *v = (__bridge_transfer NSString *)ABMultiValueCopyValueAtIndex(mv, j);
                    if (v.length) [tels addObject:v];
                }
                CFRelease(mv);
            }
            NSMutableArray *mails = [NSMutableArray array];
            ABMultiValueRef em = ABRecordCopyValue(p, kABPersonEmailProperty);
            if (em) {
                CFIndex m = ABMultiValueGetCount(em);
                for (CFIndex j = 0; j < m; j++) {
                    NSString *v = (__bridge_transfer NSString *)ABMultiValueCopyValueAtIndex(em, j);
                    if (v.length) [mails addObject:v];
                }
                CFRelease(em);
            }
            [out addObject:@{
                @"record_id": @(ABRecordGetRecordID(p)),
                @"first": first,
                @"last": last,
                @"display": [NSString stringWithFormat:@"%@%@", org.length ? org : @"",
                             org.length ? @"" : [NSString stringWithFormat:@"%@%@", last, first]],
                @"organization": org,
                @"note": note,
                @"phones": tels,
                @"emails": mails,
            }];
        }
        CFRelease(people);
    }
    CFRelease(ab);
    return out;
}

#pragma mark - 写入

- (CSImportResult *)importContacts:(NSArray<NSDictionary *> *)contacts
                           skipDup:(BOOL)skipDup {
    CSImportResult *res = [[CSImportResult alloc] init];
    res.total = (NSInteger)contacts.count;
    NSError *err = nil;
    if (![self ensureAuthorizedWithError:&err]) {
        res.failed = res.total;
        [res.errors addObject:err.localizedDescription ?: @"未授权"];
        return res;
    }

    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) {
        res.failed = res.total;
        [res.errors addObject:@"无法打开通讯录"];
        return res;
    }

    NSMutableSet<NSString *> *phoneKeys = nil;
    NSMutableSet<NSString *> *nameKeys = nil;
    if (skipDup) {
        phoneKeys = [[self existingPhoneKeys] mutableCopy];
        nameKeys = [[self existingNameKeys] mutableCopy];
    }

    for (NSDictionary *c in contacts) {
        @autoreleasepool {
            NSString *first = c[@"first"] ?: @"";
            NSString *last = c[@"last"] ?: @"";
            NSString *phone = c[@"phone"] ?: @"";
            NSString *phoneAlt = c[@"phone_alt"] ?: @"";
            NSString *display = c[@"display"] ?: @"";
            NSString *email = c[@"email"] ?: @"";
            NSString *company = c[@"company"] ?: @"";
            NSString *title = c[@"title"] ?: @"";
            NSString *note = c[@"note"] ?: @"";

            if (skipDup) {
                NSSet *k1 = CSPhoneKeys(phone);
                NSSet *k2 = CSPhoneKeys(phoneAlt);
                BOOL dup = NO;
                for (NSString *k in k1) { if ([phoneKeys containsObject:k]) { dup = YES; break; } }
                if (!dup) for (NSString *k in k2) { if ([phoneKeys containsObject:k]) { dup = YES; break; } }
                if (!dup) {
                    NSString *nk = CSNormalizeName(display.length ? display :
                                                   [NSString stringWithFormat:@"%@%@", last, first]);
                    if (nk.length && [nameKeys containsObject:nk]) dup = YES;
                }
                if (dup) {
                    res.skippedDuplicate++;
                    continue;
                }
            }

            ABRecordRef person = ABPersonCreate();
            if (first.length) ABRecordSetValue(person, kABPersonFirstNameProperty, (__bridge CFTypeRef)first, NULL);
            if (last.length) ABRecordSetValue(person, kABPersonLastNameProperty, (__bridge CFTypeRef)last, NULL);
            if (company.length) ABRecordSetValue(person, kABPersonOrganizationProperty, (__bridge CFTypeRef)company, NULL);
            if (title.length) ABRecordSetValue(person, kABPersonJobTitleProperty, (__bridge CFTypeRef)title, NULL);
            if (note.length) ABRecordSetValue(person, kABPersonNoteProperty, (__bridge CFTypeRef)note, NULL);

            if (phone.length || phoneAlt.length) {
                ABMutableMultiValueRef mv = ABMultiValueCreateMutable(kABMultiStringPropertyType);
                CFStringRef label = kABPersonPhoneMobileLabel;
                if (phone.length) {
                    ABMultiValueAddValueAndLabel(mv, (__bridge CFTypeRef)phone, label, NULL);
                }
                if (phoneAlt.length && ![phoneAlt isEqualToString:phone]) {
                    ABMultiValueAddValueAndLabel(mv, (__bridge CFTypeRef)phoneAlt, label, NULL);
                }
                ABRecordSetValue(person, kABPersonPhoneProperty, mv, NULL);
                CFRelease(mv);
            }
            if (email.length) {
                ABMutableMultiValueRef mv = ABMultiValueCreateMutable(kABMultiStringPropertyType);
                ABMultiValueAddValueAndLabel(mv, (__bridge CFTypeRef)email,
                                             kABPersonHomePageLabel ? (__bridge CFStringRef)@"home" : (__bridge CFStringRef)@"home",
                                             NULL);
                ABRecordSetValue(person, kABPersonEmailProperty, mv, NULL);
                CFRelease(mv);
            }

            if (ABAddressBookAddRecord(ab, person, NULL)) {
                res.imported++;
                if (skipDup) {
                    [phoneKeys unionSet:CSPhoneKeys(phone)];
                    [phoneKeys unionSet:CSPhoneKeys(phoneAlt)];
                    NSString *nk = CSNormalizeName(display.length ? display :
                                                   [NSString stringWithFormat:@"%@%@", last, first]);
                    if (nk.length) [nameKeys addObject:nk];
                }
            } else {
                res.failed++;
                if (res.errors.count < 20) {
                    [res.errors addObject:[NSString stringWithFormat:@"写入失败: %@", display]];
                }
            }
            CFRelease(person);
        }
    }

    CFErrorRef saveErr = NULL;
    BOOL saved = ABAddressBookSave(ab, &saveErr);
    if (!saved) {
        NSString *msg = saveErr ? (__bridge_transfer NSString *)CFErrorCopyDescription(saveErr) : @"保存失败";
        res.failed += res.imported;
        res.imported = 0;
        [res.errors addObject:msg ?: @"保存失败"];
        if (saveErr) CFRelease(saveErr);
    }
    CFRelease(ab);
    return res;
}

- (NSInteger)clearAllContacts {
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return 0;
    CFArrayRef people = ABAddressBookCopyArrayOfAllPeople(ab);
    NSInteger removed = 0;
    if (people) {
        CFIndex n = CFArrayGetCount(people);
        for (CFIndex i = 0; i < n; i++) {
            ABRecordRef p = CFArrayGetValueAtIndex(people, i);
            if (ABAddressBookRemoveRecord(ab, p, NULL)) removed++;
        }
        CFRelease(people);
    }
    ABAddressBookSave(ab, NULL);
    CFRelease(ab);
    return removed;
}

- (NSInteger)removeRecordIDs:(NSArray<NSNumber *> *)ids {
    ABAddressBookRef ab = ABAddressBookCreateWithOptions(NULL, NULL);
    if (!ab) return 0;
    NSInteger removed = 0;
    for (NSNumber *n in ids) {
        ABRecordRef p = ABAddressBookGetPersonWithRecordID(ab, (ABRecordID)[n intValue]);
        if (p && ABAddressBookRemoveRecord(ab, p, NULL)) removed++;
    }
    ABAddressBookSave(ab, NULL);
    CFRelease(ab);
    return removed;
}

@end
