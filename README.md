# iOS 通讯录工坊

USB 直连 iPhone，批量生成真实号段联系人并写入「通讯录」。
生成 → 查重 → 导入 → 备份，全流程本地完成。

![界面预览](docs/preview.png)

---

## 一句话原理

iPhone 的通讯录数据库**不是唯一数据源**，`addressbookd` 进程内存才是。
从外部直接改 `AddressBook.sqlitedb` 再还原，会被 `addressbookd` 用内存旧状态回写覆盖，
而且 `restore` 会破坏 SpringBoard 状态（**实测会导致触屏失灵，需重启恢复**）。

所以本项目让**设备端一个持有正式授权的 App 调用 `AddressBook.framework`** 写入，
等价于手工点「新建联系人」，由 `addressbookd` 自己落盘，内存与磁盘天然一致，无需重启。

```
┌──────────────┐   HTTP    ┌───────────────┐   usbmuxd   ┌──────────────────────┐
│ Electron GUI │ ────────► │ Python 后端    │ ──TCP隧道──►│ iPhone: 通讯录工坊    │
│  （界面）      │ ◄──────── │ FastAPI       │             │ AddressBook.framework│
└──────────────┘ WebSocket └───────────────┘             └──────────────────────┘
                                   │                                │
                                   └────── MobileBackup2 只读 ───────┘
                                          （备份 / 查重用）
```

---

## 功能

| 功能 | 说明 |
|---|---|
| 真实号段生成 | 号码由 `libphonenumber` 官方元数据实时采样，实测 40/40 通过 `is_valid_number()` 校验 |
| 国家/地区 | 59 个：中/美/英/日/韩/俄/印/巴西/越南/泰国/印尼/沙特/德/法/意… |
| 随机姓名 | 按地区匹配本地化姓名池（中文、拉丁、西里尔、日文、韩文、阿拉伯、泰文、印地…） |
| 数量控制 | 总数均分 / 每国各生成，1–5000 条 |
| 号段过滤 | 可指定前缀，如 `138` |
| 三重去重 | 设备已有 / 历史导入 / 本批内部，号码多形态归一 + 姓名归一 |
| 一键清空 | 设备端 App 调用 `ABAddressBookRemoveRecord` |
| 一键备份 | MobileBackup2 只读拉取，导出 vCard + JSON |
| 导入模式 | 追加（保留原有）/ 覆盖（先清空） |

**去重的号码归一**：`+8613800138000`、`8613800138000`、`013800138000`、`13800138000`
被视为同一个号码 —— 四种写法产生同一组比对键。

---

## 环境要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10/11 x64 |
| Python | 3.9+（**安装包自带便携运行时，无需另装**） |
| iPhone | iOS 14+，**已安装 TrollStore**（用于安装设备端 App） |
| 其他 | iTunes 或 Apple Mobile Device Support（提供 usbmuxd） |

---

## 快速开始

### 第 1 步：编译设备端 App

设备端 App 用 GitHub Actions 云端编译，**不需要 Mac**：

1. 把本仓库 push 到你的 GitHub
2. 打开 **Actions → Build ContactStudio Agent (.tipa) → Run workflow**
3. 等约 3–5 分钟，下载 artifact `ContactStudioAgent-tipa`

本地有 Mac 也可以直接编译：

```bash
cd ios-agent
xcodebuild -project ContactStudioAgent.xcodeproj -scheme ContactStudioAgent \
  -configuration Release -sdk iphoneos -arch arm64 \
  CODE_SIGNING_ALLOWED=NO build
mkdir Payload && cp -R build/Release-iphoneos/ContactStudioAgent.app Payload/
ldid -SSources/agent.entitlements Payload/ContactStudioAgent.app/ContactStudioAgent
zip -qry ContactStudioAgent.tipa Payload
```

### 第 2 步：安装到 iPhone

把 `.tipa` 传到手机（微信 / 邮件 / AirDrop 均可），用 **TrollStore 打开并安装**。
安装后桌面出现「通讯录工坊」。

### 第 3 步：启动 PC 工具

**安装包**：双击 `iOS通讯录工坊-1.0.0-x64.exe` 安装后运行。

**源码运行**：

```bash
python -m pip install -r backend/requirements.txt
python scripts/build_runtime.py      # 可选：构建便携运行时
cd desktop && npm install
npm start                            # 开发运行
npm run build                        # 打包 exe
```

### 第 4 步：开始使用

1. 数据线连 iPhone，**解锁屏幕**，点「信任」
2. 在 iPhone 上**打开「通讯录工坊」并保持运行**
3. PC 端侧栏显示 `iPhone · 15.x · USB`，`Agent 在线`
4. 选国家 → 设数量 → 生成 → 查重 → 导入

---

## 项目结构

```
.
├── backend/
│   ├── app/
│   │   ├── generator.py        随机联系人（姓名 + 真实号段）
│   │   ├── segment_sampler.py  从 libphonenumber 正则采样真实号段
│   │   ├── vcard.py            vCard 3.0 生成与解析
│   │   ├── abdb.py             AddressBook.sqlitedb 读写（备份解析）
│   │   ├── device.py           usbmux 隧道 / AFC / 只读备份
│   │   ├── compat.py           pymobiledevice3 跨版本兼容层
│   │   ├── store.py            存储 + 去重引擎
│   │   └── server.py           FastAPI 接口
│   ├── web/                    前端界面（纯 HTML/CSS/JS，无框架）
│   ├── run.py                  启动入口
│   └── requirements.txt
├── desktop/
│   ├── main.js                 Electron 主进程（内嵌后端 + 日志）
│   ├── preload.js              IPC 桥
│   └── package.json
├── ios-agent/                  设备端 App（Objective-C）
│   ├── Sources/
│   │   ├── CSAddressBook.m     通讯录读写核心
│   │   ├── CSHTTPServer.m      内置 HTTP 服务（端口 8899）
│   │   ├── CSStatusViewController.m  设备端兜底界面
│   │   └── agent.entitlements
│   └── ContactStudioAgent.xcodeproj
├── scripts/
│   ├── build_runtime.py        构建便携 Python 运行时
│   └── _verify_runtime.py      运行时自检
├── .github/workflows/build-agent.yml
└── docs/preview.png
```

---

## 技术要点（实测记录）

设备：iPhone 8（`iPhone9,1`）· iOS 15.8.4（`19H390`）· TrollStore

| 通道 | 结果 | 说明 |
|---|---|---|
| `usbmuxd` USB | ✅ | 设备枚举、lockdown、服务启动 |
| AFC `/PublicStaging` | ✅ 读写 | PC → 设备投放文件 |
| `house_arrest` `/Documents` | ✅ 读写 | App 沙盒数据交换 |
| MobileBackup2 `backup` | ✅ | 只读拉取通讯录数据库（备份 / 查重） |
| MobileBackup2 `restore` | ❌ **弃用** | `addressbookd` 内存回写覆盖；破坏 SpringBoard |
| SSH (22) | ❌ | TrollStore 原生不带 SSH |
| `TrollStore` | `platform-application=True` | 签名与权限基础 |

### 还原法为什么不行（实测证据）

注入 3 条联系人后执行 `restore`：

- 设备返回 `ErrorCode: 0`（成功）
- 立刻回传数据库：`ABPerson = 0`，3 条全部消失
- 但 `sqlite_sequence` 的 `ClientCursor` 从 **138 → 139** —— 数据库**确实写入过**，
  随后被 `addressbookd` 用内存状态覆盖
- `_UniqueIdentifier`、`ABStore.guid` 全程未变 —— 该进程自始至终没有重启

结论：`restore` 是"和活着的 `addressbookd` 抢写同一个文件"，必输。
必须让 `addressbookd` 自己写。

### pymobiledevice3 版本差异

9.x 与 11.x 对 `AfcService` 的同步/异步实现不同，且带装饰器的方法
`inspect.iscoroutinefunction()` 会误报 `False`。`backend/app/compat.py` 用
「调用后看返回值是否可等待」的方式统一处理，两个版本都已实测通过。

### 关键数据库结构

```
ABStore.ROWID = 0                    -- 本地存储
ABPerson.StoreID → ABStore.ROWID
ABMultiValue.property: 3=电话 4=邮箱
ABMultiValue.label:    3=手机 1=住宅
ABPerson.guid NOT NULL               -- 需自行生成大写 UUID
触发器依赖 ab_generate_guid() / ab_update_value_from_trigger()
```

---

## 常见问题

**Q：侧栏显示「Agent 未运行」**
在 iPhone 上打开「通讯录工坊」App。iOS 会挂起后台 App，请让它在后台或前台常驻。

**Q：导入报 503**
同上，Agent 没在跑。

**Q：触屏失灵 / 白屏**
旧版还原方案导致的 SpringBoard 状态异常。本项目已弃用该方案。
若已出现，用 USB 重启即可恢复（不依赖屏幕触控）：

```bash
python -m pymobiledevice3 diagnostics restart
```

**Q：找不到设备**
1. 换一根**能传数据**的线（很多线只能充电）
2. 解锁 iPhone 并点「信任」
3. `Get-Service "Apple Mobile Device Service"` 应为 Running

**Q：号码看起来像假的**
号段是真的，号码是随机采样。`libphonenumber` 的 mobile 正则限定了运营商号段，
每个号码都过了 `is_valid_number()` 校验。不保证号码真实存在（不存在无害），
但格式和号段分布与真实号码一致。

**Q：设备端 App 编译失败**
检查 Actions 日志里的 `xcodebuild` 输出，多为 `project.pbxproj` 的 scheme 未共享。
本项目已配置共享 scheme（`xcshareddata/xcschemes`）。

---

## 免责声明

本工具面向通讯录数据管理与测试场景。请仅在你拥有或已获授权的设备上使用，
并遵守当地法律法规。
