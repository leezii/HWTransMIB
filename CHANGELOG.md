# Changelog

本项目所有显著变更记录在此。版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [v0.9.1] - 2026-12-12

### 变更

- **用户数据目录一次性迁移**:首次升级时把旧版 `~/.hwtransmib` 的内容复制到平台惯例目录(macOS `~/Library/Application Support/hwtransmib`、Windows `%LOCALAPPDATA%\hwtransmib`、Linux `$XDG_DATA_HOME/hwtransmib`),源目录保留、跳过可重建的编译缓存;迁移失败(权限/磁盘)时继续沿用旧目录,不丢数据。此前只要旧目录存在就永远停在那里,平台目录对老用户从不生效
- **`IndexSpec.value_kind` 枚举优先**:整数枚举列本身也是 `is_integer=True`,此前先判整数使 `value_kind="enum"` 永远取不到;现在枚举列正确标记为 `enum`,纯整数仍是 `integer`

### 修复

- **导入取消不再造成前后端状态分歧**:`ImportService` 改为「候选解析器」模式——`prepare()` 只构造、不替换,`execute()` 在编译成功且未被取消时才提交解析器与树。此前取消会丢弃界面结果,但后台的解析器/树已被换成新 MIB,导致界面显示旧树、后台已是新数据;重新导入全部失败时同样保留上一次成功的状态
- **编译阶段进度条改为不确定进度**:编译是 PySMI 的单次阻塞调用,无法按文件汇报,此前进度条停在 `(n-1)/n` 看起来像卡死;现在切到忙碌状态并显示"正在编译 MIB…"
- **搜索不再堆积旧查询**:派发新搜索前清空线程池中尚未开始的旧任务。单线程池下排队的旧查询会让最新结果排在它们之后才出来
- **MIB 描述/状态文本恒为空**:PySnmp 的 `MibBuilder.loadTexts` 默认 `False`,而 `add_mib_compiler` 会把该值快照进 `PyFileBorrower(genTexts=...)`,项目此前从未设置,于是生成的 `.py` 里被 `if mibBuilder.loadTexts:` 守卫的 `setDescription` 全部不执行——属性面板的描述区始终为空、按描述搜索恒为 0 命中。现在在 `add_mib_compiler` 之前打开 `loadTexts`,编译时传 `genTexts=True`;并把编译器 destination 指向应用自己的缓存目录,不再让 `~/.pysnmp/mibs` 被注册成排在前面的搜索源(那里的无文本旧产物会静默遮蔽新编译结果,且不受本项目缓存失效管理)
- **编译缓存增加产物格式版本**(`texts1`):修复前的缓存不含描述文本,仅靠依赖版本无法区分,升级后会继续加载旧产物
- **`resource_dir()` 在 zipimport 形态下返回悬空路径**:此前直接 `return` `as_file(...)` 上下文内的路径,上下文退出后临时目录即被删除(图标/QSS 静默失效)。现在常规安装直接返回真实路径,非文件系统形态解压到进程级临时目录并保留;Python 3.11 上 `as_file` 不支持目录时仍回退为 None

### 重构

- `MainWindow` 移除仅为测试保留的兼容属性(`_search_svc` / `_last_search_results` / `_import_running` / `_import_progress_dialog`)与转发方法(`_on_search` / `_on_search_result_activated` / `_on_import_cancelled`),测试改用 `_search_ctl` / `_import_ctl`
- 应用图标路径收敛到 `resources.app_icon_path()`,`MainWindow` 不再在方法内导入私有的 `app._app_icon_path`(消除循环依赖)

### 性能

- **宽节点行号查找**:`MibTreeModel.parent()` / `index_from_oid()` 原先每次都 `children.index()` 线性扫描,上千个兄弟时单次约 0.8ms、全量展开退化为 O(n²)。现在仅当父节点子女数超过 64 时建一次 id→行号 映射,2000 兄弟下 `parent()` 全量遍历 204ms → 2.4ms;窄节点仍走线性扫描,不额外占内存
- **描述区重排开销**:此前每次重排都新建 `QTextDocument` 并全文排版,拖动窗口时 40KB 描述约 36ms/次、80KB 约 72ms/次,选中长描述节点也要额外耗时。现在复用测量文档、按 (文本, 宽度) 缓存测量结果(只改高度时 0ms),并对超长文本只排版到 220px 上限所需的前若干字符——测量耗时恒定约 3.6ms,不再随文本长度增长;控件内仍保留全文,可滚动查看

### 测试

- 新增 3 条回归测试:解析器层 `loadTexts` 生效(描述与 STATUS 非空)、`MibTreeBuilder` 把描述带到 `MibNode`、按描述搜索命中;`compiled_cache_dir` 断言包含产物格式版本
- 新增 2 条描述区测试:只改高度不重新排版、超长描述测量被截断且显示高度仍封顶
- 新增 3 条导入/搜索测试:编译完成后取消保留原状态、重新导入全部失败保留原状态、新搜索清空待处理任务
- 新增 6 条目录/类型测试:旧数据目录迁移、跳过缓存子目录、已有平台数据不覆盖、空旧目录、迁移失败回退、整数枚举索引标记为 `enum`(新增 fixture `TEST-ENUM-INDEX-MIB`)
- 测试统一隔离 `Path.home`(`tests/conftest.py` 自动 fixture),避免目录迁移逻辑触碰真实用户数据
- 新增 10 条:`paths` 平台分支(Windows 缺 `LOCALAPPDATA`、Windows/Linux 缓存目录、legacy 目录、包元数据缺失)、资源目录在 `as_file` 上下文退出后仍可用、宽父节点行号查找正确/缓存只建一次/窄节点不建缓存

## [v0.9.0] - 2026-12-08

### 新增

- **OID 构造对话框一键保存索引模板**:填好字符串索引值后点"保存为模板"即写入用户模板(`~/.hwtransmib/templates.json`),下次打开同一列自动预填。只对字符串类索引列(非整数/非枚举)生效;保留文件里已有条目、同一 OID 只覆盖不重复追加、临时文件 + `os.replace` 原子替换;随包内置模板保持只读
- **DateAndTime 索引解析与校验**:此前完全依赖 PySnmp 的 prettyIn——只认逗号格式、不校验范围(月份 13、小时 25、时区 +14:30 都会被编码)。新增 `index_codec.parse_date_and_time`,兼容 RFC 2579 显示格式与 ISO 8601(空格或 `T` 分隔、`Z`、`±HH:MM`),无时区编 8 字节、带时区编 11 字节;校验月/日/时/分/秒(允许闰秒 60)/十分之一秒/时区 ≤ ±13:00,错误信息为中文
- **`IndexSpec.value_kind`**:`string / integer / enum / dateandtime`,由 syntax 的 MRO 判定,厂商基于 DateAndTime 派生的 TC 也能识别;编码层据此分派,对话框对 DateAndTime 输入框显示格式提示

### 测试

- 新增 fixture `TEST-DATETIME-MIB` 与 32 条测试:模板写入/保留/覆盖/只读/预填,DateAndTime 解析边界(闰秒、负时区、缺省十分之一秒)、类型识别、OID 编码与校验
- 全量 416 passed,ruff / mypy 通过

## [v0.8.9] - 2026-12-08

### 界面

- **OID 列按内容自适应宽度**:按当前树里最长的 OID 计算列宽,不再默认截断;测量用数字/点的字符宽度上界做 O(n) 遍历(20 万节点约 227ms),避免逐条字体测量(4.2s)
- **两列始终撑满树区**:窗口几何恢复或放大后不再右侧留白;默认按 3:2 分配名称/OID,窗口缩放时等比重排,窄窗口优先保证 OID 内容完整、名称列保底 160px
- **描述区按内容自适应**:有 DESCRIPTION 时高度贴合文本(一行约 44px,最长 220px 后框内滚动,不挤压属性表),面板变宽/变窄时重新换行;节点没有描述时标题与文本框整体隐藏

### 测试

- 新增 11 条界面测试:OID 宽度、列宽撑满/均衡、缩放重排、描述区隐藏与高度自适应
- 全量 384 passed,ruff / mypy 通过

## [v0.8.8] - 2026-12-07

### 修复

- **Windows 上 MIB 缓存不刷新**:PySMI 的 `PyFileWriter` 用 `os.rename` 落盘,而 Windows 的 rename 不能覆盖已存在文件——修改过的 MIB 重新导入时编译失败、旧 `.py` 继续被加载,树不更新且只提示"编译失败"。现在编译前先删除比源文件旧的 `.py`/`.pyc`,让写入总是新建文件
- **CI 偶发段错误**(Ubuntu + CPython 3.11):崩溃栈始终在 PySMI/PLY 的 `lex.lex`/`yacc` 建表,触发点是后台线程首次构造解析器。解析器构造移回主线程并在进程内复用实例,导入线程改为独立 64MB 栈线程;连续 3 轮五平台 CI 全绿

### 测试

- 新增"模拟 Windows `os.rename` 语义"的缓存刷新回归测试(在 macOS/Linux 上也能守护该路径),并撤掉此前的 Windows skip
- `ImportService` 拆出 `prepare()`(读文件 + 构造解析器,主线程)与 `execute()`(编译 + 装载,工作线程);同步 `import_files()` 行为不变
- 全量 372 passed,覆盖率仍满足 85% 门槛

## [v0.8.7] - 2026-12-07

### 修复

- **OID 树根节点重复插入 iso(1)**:遍历到 `iso(1)` 时原守卫把它当普通节点插到根下,UI 出现两层 `iso`、节点数多算 1;现在跳过根节点,并用 cache 长度计数(顺带修掉被跳过的 `itu-t(0.x)` 也计数的问题)
- **字符串索引列的数字输入被误当整数**:`DisplayString`/`SnmpAdminString` 索引输入 `"100"` 时曾被转成 int 交给 PySnmp,按定长字符串编码而抛 `ValueConstraintError` 或生成错误 OID;现在 `is_integer=False` 时一律按字符串编码,`isdigit` 兜底只用于旧数据
- **取消导入被误判**:关闭 `QProgressDialog` 会补发 `canceled`,导致正常完成被当成"已取消";改为先取取消状态再关对话框
- **后台导入偶发崩溃加固**:PySMI/PLY 首次编译巨型正则若发生在工作线程,曾在 CI 的 CPython 3.11 上触发段错误;现在导入前在主线程预热词法器,并用全局锁串行化 PySMI 编译

### 性能

- **搜索**:索引构建时预计算名称/描述小写,并把匹配移出 UI 线程(`QThreadPool` + generation 丢弃过期结果)。官方基准 20 万节点平均 58.1ms → 37.8ms,P95 94.1ms → 66.8ms
- **导入 / 启动重载**:解析改到线程池,手动导入提供可取消进度条,启动自动重载延后到事件循环并先显示窗口,不再"双击图标后几秒无反应"

### 重构

- `main_window` 拆出 `SearchController` 与 `ImportController`(860 行 → 698 行);`MibNode` 新增 `row_ancestor()/first_row_child()/index_specs_of()`,收敛三处重复的沿父链查找
- 数据/缓存目录统一到 `paths.py`:遵循平台惯例,旧 `~/.hwtransmib` 存在时继续沿用;编译缓存独立到平台缓存目录并带 `pysnmp/pysmi` 版本段,依赖升级后旧产物自动失效

### 质量与测试

- mypy 对 `hwtransmib.kernel.*` 开启严格模式(补 16 处注解);`tree_builder` 覆盖率 83% → 99%
- 新增搜索性能门禁(20 万节点 >50ms 记 xfail),每周一定时任务打开
- 测试套件 101s → 23.7s:解析 fixture 共享编译缓存、成对用例参数化、去重 `make_window`/`patch_dialog`、去掉 `QTest.qWait` 忙等与冒烟固定 20s 等待

### 构建与 CI

- 测试套件抽成可复用工作流 `test-suite.yml`,`test.yml` 与 `build.yml` 共用;补 Windows 3.11 测试、并发控制
- 发布链路增加可选的 macOS 签名/公证步骤(以 `HAS_APPLE_CERT` 门控,缺少 secrets 时自动跳过)
- **修复 Windows 打包**:Pillow 移除后 PyInstaller 无法把 png 转成 ico,Windows 构建直接失败;新增 `app-icon.ico`(PNG 压缩的 256×256 ICO),spec 按平台选择 icns/ico/png

### 兼容性

- 已有用户继续使用 `~/.hwtransmib`,收藏/历史/模板不受影响;新安装使用各平台标准数据目录
- 编译缓存迁移到新路径且带版本段,升级后首次启动会重新编译一次标准 MIB(之后复用)

## [v0.8.6] - 2026-12-06

### 构建与分发

- **产物裁剪 102MB → 76MB**:PyInstaller 会把 `PySide6/Qt/lib` 下的 Qt 框架整批打进 `.app`,其中 QtQml/QtQuick/QtPdf/QtVirtualKeyboard/QtOpenGL 等应用从未导入的框架约 18MB,多语言翻译另有 6.6MB。新增 `tools/qt_trim.py` 作为裁剪策略(纯函数),spec 通过 `excludes` 与 `prune_binaries`/`prune_datas` 接线:产物只保留 QtCore/QtGui/QtWidgets/QtNetwork/QtDBus/QtSvg,翻译只保留中英,并移除虚拟键盘/PDF 图像插件
- **新增打包测试**:`tests/test_qt_trim.py` 覆盖裁剪策略,`tests/test_packaging.py` 守护 spec 接线与产物内容,`tests/test_bundle_smoke.py` 用 offscreen 平台实际启动构建产物并检查启动日志
- `mypy` 与 CI 的 `ruff` 检查范围纳入 `tools/`

## [v0.8.5] - 2026-12-06

### 修复

- **临时目录泄漏**:每次解析 MIB 都用 `tempfile.mkdtemp` 且从不清理,一次全量测试可堆积数百个目录(本机实测 409 个、约 120MB)。改为 `TemporaryDirectory` 持有生命周期,新增 `MibParser.close()`,`ImportService` 重新导入前关闭旧 parser;测试断言目录确实被删除
- **导入异常导致应用崩溃**:手动导入与启动自动重载过程中 PySnmp/PySMI 抛异常原会向上冒泡,windowed 打包下表现为窗口直接消失。现在捕获并写日志:手动导入弹错误框(附日志路径),自动重载在状态栏提示失败
- **收藏/历史表双击进入编辑**:Qt 默认 EditTriggers 含 `DoubleClicked`,双击“跳转/复制”的同时会弹出内联编辑器。两表改为 `NoEditTriggers`
- **键盘导航不刷新属性面板**:树只监听 `clicked`,用方向键切换节点时详情区不更新。改为监听 `selectionModel().currentChanged`
- **JSON 顶层非对象导致崩溃**:`config.json` 等被手工改成数组/字符串时,`read()` 原样返回,后续 `["key"]` 抛 TypeError。现在非对象视为损坏,备份后回退默认值
- **未捕获异常无痕迹**:新增滚动日志 `~/.hwtransmib/hwtransmib.log`(1MB × 3 备份)与全局 `excepthook`,异常写日志并弹提示

### 清理

- 移除 uv 模板残留 `hwtransmib.hello()`,以及未使用 API:`MibTreeBuilder._syntax_of_symbol`、`MibParser.builder`、`MibTreeModel.reset_root`、`MibNode.name_path` 及对应测试
- `tests/test_smoke.py` 从 `assert 1 + 1 == 2` 改为“导入全部子模块”的冒烟测试
- `_extract_named_values` 的静默异常补 `logger.debug`
- 移除未使用的 `pillow` 开发依赖,删除本地实验文件 `test_exclude.spec`

### 新增与体验

- **拖拽导入**:MIB 文件可直接拖入主窗口导入(仅接受存在的本地文件)
- **导入目录记忆**:文件对话框默认定位到上次导入目录
- **搜索提示完善**:搜索框提示包含“描述”;结果达到上限时显示“仅显示前 N 条,请细化关键词”
- **对象释放**:树/收藏/历史右键菜单与 OID 构造对话框在关闭后 `deleteLater`,避免长会话累积 Qt 对象

### 性能

- **MIB 编译缓存**:新增 `~/.hwtransmib/compiled` 持久缓存,按源文件 mtime 复用已编译 `.py`(`PyFileSearcher`),跨启动生效;显式导入的模块用真实文件 mtime 构造 `MibInfo`,避免缓存永久失效。无缓存时仍使用一次性临时目录
- **搜索基准扩展**:`bench_search.py` 支持真实 IF-MIB + 可配置规模合成树(`--nodes`,默认 20 万)。实测 2 万节点 5.7ms、5 万节点 14ms、20 万节点 56ms;常用规模维持 YAGNI,暂不引入索引
- **macOS 打包迁移 onedir**:改用 `COLLECT + BUNDLE`,消除 PyInstaller 6.16+ 对 onefile+.app 的弃用警告(v7 将报错);产物仍为单个 `HWTransMIB.app`

### 工程化

- **发布前测试门禁**:`build.yml` 新增 `test` job,`build` 设置 `needs: test`,测试失败不再产出 release 包
- **覆盖率门槛**:CI 测试命令加 `--cov-fail-under=85`,防止覆盖回退
- **类型检查**:引入 mypy(30 个源文件 0 错误),`pyproject.toml` 增加 `[tool.mypy]` 配置,dev 依赖加入 `mypy`
- **包元数据**:补齐 PEP 639 `license`/`license-files`(MIT)、`keywords`、`classifiers`、`Project-URL`
- **单实例保护**:基于 `QLocalServer` 的实例锁,重复启动直接退出(实测 0.28s),避免多开覆盖 `~/.hwtransmib` 配置
- **跨平台 CI**:测试矩阵增加 `macos-latest` 冒烟 job
- **协作配套**:新增 `.pre-commit-config.yaml`(ruff + mypy)、`.github/dependabot.yml`、`CONTRIBUTING.md`
- **测试补充**:`persistent_tree_view` 展开逻辑(4)、`detail_panels` OID 单元格缺失边界(1)、`json_store` 写入/备份失败(2)、主窗口收藏切换/复制/跳转/构造(4)、编译缓存(4)、单实例(4)、应用入口装配(3)、拖拽/搜索/目录记忆等 UI 行为(11)
- **修复**:历史表右键在 OID 单元格缺失时 `None.text()` 崩溃;顺带消除菜单 lambda 返回元组导致的可读性问题

### 测试

- 新增 47 个用例(第一批 12 + 第二批 11 + 第三批 24),移除 2 个死代码测试;总数 263 → 308,总覆盖率 86% → 93%(CI 门槛 85%)

## [v0.8.4] - 2026-12-06

### 变更

- **公共模板数据内建**:`templates.json` 由纯用户文件改为随包分发的公共数据(`src/hwtransmib/kernel/data/templates.json`),安装后开箱即用;仍保留 `~/.hwtransmib/templates.json`,按“内置 → 用户”顺序加载,同 OID 用户条目覆盖内置,其余条目合并
- **多来源容错**:`StringTemplateStore` 支持多文件来源,单个文件缺失/JSON 非法/非 UTF-8 只跳过该来源,不影响其他来源已加载的模板
- **打包同步**:`pyproject.toml` 的 `force-include` 与 `hwtransmib.spec` 的 `datas` 均加入 `kernel/data`,wheel 与单文件产物都携带内置模板

### 测试

- 新增 11 个用例:多来源合并/后来源覆盖/坏来源容错(3)、内置数据文件存在性与字段完整性(2)、默认内置路径解析 + 导入后内置生效 + 用户覆盖内置 + 用户文件缺失回退内置(4)、打包配置静态断言(2)

## [v0.8.3] - 2026-07-03

### Python 版本矩阵

#### CI
- **多版本测试矩阵**:Test workflow 拆为 `lint`(单版本 3.11 跑 ruff)+ `test`(3.11/3.12/3.13 矩阵跑 pytest,`fail-fast: false`)三个版本实测 252 测试全过。此前 CI 仅跑 3.11
- **兼容性确认**:PySide6 6.11.1 用 `cp310-abi3` stable ABI wheel(`requires-python: <3.15,>=3.10`),pysnmp 7.1.27 `requires-python: >=3.10`,3.12/3.13 均有可用 wheel
- **修复 venv 覆盖坑**:job 级设 `UV_PYTHON` 环境变量。否则 `uv run` 读 `.python-version`(3.11)会重建 venv 覆盖矩阵版本,导致 3.12/3.13 实际未在对应版本运行

## [v0.8.2] - 2026-07-03

### CI 测试可移植性修复

v0.8.1 新增的 Test workflow 在 CI 上首次暴露两个本地无法发现的既有问题,本版修复使 CI 测试全绿。

#### 修复
- **headless Linux 上 Qt 段错误**:CI 的 Ubuntu runner 无显示服务器,Qt 创建 widget 时崩溃(`Fatal Python error: Aborted`,exit 134)。Test workflow 设置 `QT_QPA_PLATFORM=offscreen` + `xvfb-run` 双保险:offscreen 让 Qt 用离屏渲染,xvfb 提供虚拟帧缓冲覆盖需真实 display 的场景
- **IP-MIB 测试依赖全局缓存**(既有 bug):`test_oid_builder` / `test_tc_integer_detection` / `test_oid_builder_dialog` 的 `ip_builder` fixture 解析 `IP-MIB`,但该文件不在 `tests/fixtures/mibs/`。本地通过是假象——依赖 `~/.pysnmp/mibs/` 里某次操作的预编译缓存;CI 全新环境无此缓存,`parse(['IP-MIB'])` 加载失败 → 22 ERROR + 1 FAILED。加入真实标准 MIB 源文件:`IP-MIB`(RFC 4293)+ `INET-ADDRESS-MIB`(RFC 4001,提供 `InetVersion` TC 依赖)

## [v0.8.1] - 2026-07-03

### 工程化基线

#### 新增
- **CI 测试工作流**:新增 `.github/workflows/test.yml`,push/PR 时在 Ubuntu 上运行 ruff lint + 全量 pytest(此前 CI 仅在打 tag 时构建,测试不拦截回归)
- **ruff linter**:pyproject.toml 增加 ruff 配置(E/F/I/W/UP/B 规则集),dev 依赖加入 `ruff>=0.5`;清理 49 处问题(import 排序 22、未用 import 10、行长 5、模糊变量名 3、未用变量 3、死代码 1 等),`ruff check src tests` 全绿

#### 优化
- **过滤第三方弃用警告**:pytest `filterwarnings` 按 message 过滤 PySnmp/PySMI 的 camelCase 弃用 API 噪音(`importSymbols` 等),测试警告从 1955 降至 97(-95%),项目自身警告不再被淹没
- **导入流程去重**:`MainWindow._on_import` 与 `_auto_reload_imports` 的重复逻辑(树装配 + 服务初始化 + 布局恢复)抽取为 `_apply_loaded_tree`,两入口共用
- **节点计数复用**:`MibTreeBuilder.build()` 在构建期间顺手维护 `node_count` 属性,`ImportService` 直接读取,移除原先对整棵树的二次递归 `_count` 遍历

#### 测试
- **导入路径覆盖**:新增 `tests/ui/test_main_window_import.py`(7 个用例),覆盖手动导入成功/部分失败/全失败/取消、启动自动重载/跳过缺失文件/无记录。`main_window.py` 覆盖率 72% → 84%,总覆盖率 83% → 86%

## [v0.8.0] - 2026-07-03

### 修复

- **打包缺失 pysmi Jinja2 模板**:PyInstaller 打包时遗漏了 pysmi 的 `.j2` 模板(`mib-definitions.j2` 等 6 个),导致打包后导入外部 MIB 时触发现场编译失败,报"找不到 `mib-definitions.j2`"。`hwtransmib.spec` 的 `datas` 增加 `collect_data_files("pysmi")` 收集全部模板,保持 `pysmi/codegen/templates/` 目录结构以匹配 PySnmpCodeGen 的 `FileSystemLoader` 查找路径。内置标准 MIB 不受影响(走预编译路径,不触发 pysmi)

## [v0.7.0] - 2026-07-03

### 第一档优化(代码质量 + 易用性)

#### 重构
- **拆分 main_window(706→587 行)**:抽出 `layout_persistence.py`(列宽/splitter 持久化)+ `detail_panels.py`(收藏/历史表交互)两个无状态模块,MainWindow 保持唯一状态中心

#### 新增
- **kernel 日志**:6 处静默 except 补 `logger.debug`(tree_builder 4 处、resources、main_window 图标),debug 级别 no-op,需要诊断时手动开启
- **搜索无结果反馈**:无匹配时显示"未找到匹配节点"提示而非隐藏列表

#### 修复
- **详情区隐藏后重启被锁死为 0 高度**:主 splitter 在详情隐藏时保存了 `[N, 0]` 尺寸,下次启动恢复导致详情区可见但高度 0(点详情按钮也看不到)。修复:隐藏时不保存主 splitter 尺寸 + 恢复时防御 0 值

## [v0.6.0] - 2026-07-03

### UI 三梯队优化

#### 深色模式(跟随系统)
- **QSS 变量化**:硬编码颜色改为 `@变量` 占位符,新增 `theme-light.json`/`theme-dark.json` 双主题配色(13 个 token)
- **跟随系统主题**:监听 `QStyleHints.colorSchemeChanged`,macOS/Windows 自动切换深浅,Linux 回退浅色
- 深色配色参考 Catppuccin Mocha

#### 易用性
- **键盘快捷键**:导入(Ctrl/Cmd+O)、搜索(Ctrl/Cmd+F)、详情(Ctrl+D)
- **节点图例栏**:树顶部 6 种 SVG 图标 + 文字说明(模块/子树/标量/表/行/列)
- **空状态引导**:未导入 MIB 时树区显示居中引导卡片(大图标 + 导入按钮 + 快捷键提示)

#### 复制反馈 + 错误样式
- **复制按钮闪烁**:OID 构造对话框复制后按钮临时变"✓ 已复制"(替代打断性的模态弹窗)
- **错误预览红色**:预览区错误文本用红色区分(`#dc2626`,QSS dynamic property)

#### 搜索 + 表格交互
- **搜索匹配维度标签**:列表项显示命中维度 `[名称]`/`[OID]`/`[描述]`(kernel 层 SearchResult 计算)
- **收藏/历史表行级交互**:双击跳转/复制、右键菜单(复制 OID / 取消收藏 / 跳转节点 / 删除)
- **删除历史单项**:`UserData.remove_history_entry`

## [v0.5.5] - 2026-07-02

### 修复
- **MIB 导入模块名**:使用 `DEFINITIONS` 模块名而非文件名,修复某些 MIB 导入后无法定位节点的问题

## [v0.5.0] - 2026-07-02

### OctetString 模板预填

#### 新增
- **字符串类索引列模板预填**:构造表列 OID 时,对 OctetString/IpAddress/PhysAddress 等字符串类索引列按列 OID 精确匹配,从 `~/.hwtransmib/templates.json` 预填纯文本模板,用户稍作修改即可
- **StringTemplateStore**(kernel):容错读取 JSON + 按 OID 查询,文件缺失/损坏/非 UTF-8 均不崩溃
- **UserData.base_dir 属性**:暴露用户数据目录供外部拼资源路径

#### 容错
- `reload()` 防 shape-malformed JSON(合法 JSON 但形状错误)和 UnicodeDecodeError(非 UTF-8 文件)

## [v0.3.0] - 2026-07-01

### 详情面板优化

#### 新增
- **详情区可拖动 splitter**:属性面板 ↔ 收藏/历史 Tab,宽度可调
- **历史表 4 列**:时间 / OID / 节点 / 索引,索引列多行显示联合索引
- **列宽持久化**:详情 splitter 比例 + 收藏/历史表列宽记忆
- **历史记录索引值**:`build_and_record` 记录 index_values,历史表展示

### TC 枚举自动补全

#### 新增
- **OID 构造器 TC 枚举补全**:带枚举的索引列(如 InetVersion)输入时下拉匹配枚举名(ipv4/ipv6)
- **枚举名索引编码**:kernel 接受 TC 枚举名,PySnmp 按名编码为对应整数
- **枚举值范围校验**:超出枚举值范围的数字被拒绝

## [v0.2.2] - 2026-06-30

### 修复
- **历史按时间倒序**:历史记录按 timestamp 倒序显示(修复 LRU 插入顺序与 timestamp 不一致时乱序)

## [v0.2.1] - 2026-06-30

### 修复
- **0 列宽导致树空白**:config 里保存的 0 列宽被忽略,回退默认 2:1 比例(修复异常布局状态导致树内容完全看不见)

## [v0.2] - 2026-06-28

### 中优先级优化

#### 新增
- **搜索结果下拉列表**:实时匹配 + 点击跳转
- **历史表时间列**:格式化时间戳显示
- **AUGMENTS 回归测试**:ifXTable 继承 ifEntry 索引的测试覆盖
- **IMPLIED 索引回归测试**:SNMP-COMMUNITY-MIB 隐式索引

#### 性能
- **搜索基准**:6184 节点 P95 0.49ms/0.93ms,无需优化(YAGNI)

### TC 包装整数类型检测

#### 修复
- **TC 包装整数索引检测**:通过 PySnmp 基类链准确识别 TC 包装类型(如 InetVersion/InterfaceIndex),避免误判为字符串

### 文档 + CI
- **README + MIT LICENSE**:开发者指南(架构/测试/打包)
- **CI 缓存**:uv cache + actions 升级到 Node 24 运行时

## [v0.1.1] - 2026-06-28

### 打包(PyInstaller + 三平台 CI)

#### 新增
- **PyInstaller 打包**:`hwtransmib.spec` + `build.sh`,macOS 产出 `.app`
- **三平台 CI**:GitHub Actions 自动构建 macOS/Windows/Linux,tag 触发发布到 Releases
- **macOS .icns 图标**
- **标准 MIB 随包分发**:通过 importlib.resources 兼容 PyInstaller

#### 修复
- **CI Release 权限**:补充 `contents:write` 权限
- **CI spec 文件**:`*.spec` ignore 规则误排除打包配置,改为例外提交

## [v0.1] - 2026-06-26

### 首次发布:SNMP MIB 浏览与 OID 构造工具

#### 内核层(kernel,纯 Python 无 Qt 依赖)
- **MIB 解析**:封装 PySnmp 7.1 MibBuilder + PySMI 宽松编译(容忍厂商 MIB 尾随逗号等语法瑕疵)
- **OID 层级树**:按 OID 层级组织,节点类型推断(MODULE/SUBTREE/SCALAR/TABLE/ROW/COLUMN)+ 索引提取
- **OID 构造引擎**:复用 PySnmp `getInstIdFromIndices` 的 SNMP 索引编码(标量 `.0`、表列索引、多列复合索引、IMPLIED 字符串)
- **模糊搜索**:名称/OID/描述子串匹配,完整 OID 精确命中优先

#### 持久化层
- **JsonStore**:原子写入(临时文件 + os.replace)+ 损坏时备份回退
- **UserData**:config/imports/favorites/history 四存储,收藏按 OID 去重,历史 LRU(上限 200)

#### 服务层
- **ImportService / OidBuildService / SearchService**:编排 kernel + persistence

#### UI 层(PySide6)
- **MIB 树**:展开状态记忆、2:1 列宽、树主题应用图标
- **属性面板**:键值对展示(SYNTAX/ACCESS/STATUS/DESCRIPTION 等)+ 索引构成
- **OID 构造对话框**:实时预览、上下文菜单、收藏、自动重载上次导入

#### 测试
- **真实 MIB fixtures**(IF-MIB、SNMPv2-*、IANAifType)
- **内核覆盖率 ≥90%**

---

## 版本约定

- **主版本**:不兼容的 API 变更
- **次版本**:向下兼容的新功能
- **修订号**:向下兼容的缺陷修复
