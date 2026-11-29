//
//  CSVersion.m
//
#import "CSVersion.h"

NSString * const CSAppVersion = @"1.3.0";
NSString * const CSAppBuild = @"3";
NSString * const CSAppVersionFull = @"v1.3.0 (3)";

// __DATE__ 和 __TIME__ 展开为 C 字符串常量（如 "Nov 29 2026"）。
// 在 ObjC 里它们需要 @ 前缀才是 NSString，但不能两个宏直接拼：
//   @"..." 与 C 字符串混用时，用 NSString 的字符串字面量拼接是不允许的。
// 正确做法是用 @# 转字符串化，或者用 stringWithFormat。
NSString * const CSBuildDate = @__DATE__;
