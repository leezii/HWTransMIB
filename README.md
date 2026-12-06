# HWTransMIB

跨平台的 SNMP MIB 浏览与 OID 构造工具。导入 MIB 文件,以树形结构浏览,查看节点属性,搜索节点,对选中节点交互式构造完整 OID 访问字符串。

## 功能特性

### MIB 浏览与构造

- **MIB 导入解析** —— 支持纯文本 MIB、多文件批量导入、自动跨文件依赖解析;支持把 MIB 文件直接拖入窗口导入;内置宽松解析器容忍厂商 MIB 的常见语法瑕疵(尾随逗号等)
- **OID 层级树** —— 按 OID 层级组织,展开状态记忆(关闭重开自动恢复)
- **节点属性面板** —— 键值对展示(SYNTAX/ACCESS/STATUS/DESCRIPTION 等),DESCRIPTION 独立可滚动文本区(等宽字体);TABLE/ROW 节点显示索引构成(列名/OID/类型/IMPLIED)
- **模糊搜索** —— 实时匹配节点名称/OID/描述,结果列表显示命中维度标签(`[名称]`/`[OID]`/`[描述]`),点击跳转
- **OID 构造** —— 标量(`.0`)、表列索引、多列复合索引、IMPLIED 字符串、TC 包装整数类型(防崩溃);带枚举的索引列下拉补全(如 InetVersion 的 ipv4/ipv6)
- **OctetString 模板预填** —— 字符串类索引列按列 OID 精确匹配:先查随包分发的公共模板(`kernel/data/templates.json`),再用 `~/.hwtransmib/templates.json` 覆盖/补充;命中即预填,稍作修改即可
- **收藏与历史** —— 收藏节点、OID 构造历史(带时间戳);收藏/历史表支持双击跳转/复制、右键菜单(复制 OID / 取消收藏 / 跳转节点 / 删除),重启后保留

### 界面与交互

- **跟随系统深色模式** —— macOS/Windows 自动切换深浅主题(基于 Qt QStyleHints,深色配色参考 Catppuccin Mocha);Linux 不支持时回退浅色
- **键盘快捷键** —— 导入(Ctrl/Cmd+O)、搜索(Ctrl/Cmd+F)、详情(Ctrl+D)
- **节点图例栏** —— 树顶部显示 6 种节点类型图标说明(模块/子树/标量/表/行/列)
- **空状态引导** —— 未导入 MIB 时显示居中引导卡片(大图标 + 导入按钮 + 快捷键提示)
- **复制反馈** —— OID 构造对话框复制后按钮闪烁提示(替代打断性的模态弹窗);输入错误时预览文本红色区分
- **SVG 图标** —— 全 UI 用自定义 SVG 图标(替代跨平台渲染不一致的 Emoji)
- **布局持久化** —— 窗口几何、树展开状态、各表格列宽、splitter 比例全部记忆
- **单实例运行** —— 重复启动不会打开第二个窗口,避免并发覆盖 `~/.hwtransmib` 配置

### 打包

- **三平台打包** —— macOS/Windows/Linux 单文件可执行,零运行时依赖

## 技术栈

- Python ≥ 3.11
- [PySide6](https://www.qt.io/) —— Qt GUI
- [PySnmp 7.1](https://docs.lextudio.com/pysnmp/) + [PySMI](https://github.com/lextudio/pysmi) —— MIB 解析与索引编码
- [uv](https://docs.astral.sh/uv/) —— 环境与依赖管理

## 快速开始(开发环境)

### 环境要求

- [uv](https://docs.astral.sh/uv/) (安装:`curl -LsSf https://astral.sh/uv/install.sh | sh`)

### 安装与运行

```bash
git clone https://github.com/leezii/HWTransMIB.git
cd HWTransMIB
uv sync --extra dev        # 安装依赖(含开发工具)
uv run hwtransmib          # 启动应用
```

## 测试

```bash
uv run pytest              # 全量测试
uv run pytest tests/kernel --cov=hwtransmib.kernel --cov-report=term   # 内核覆盖率(≥90%)
uv run ruff check src tests  # 代码规范
uv run mypy                  # 类型检查(仅 src)
```

性能基准(大 MIB 搜索耗时):

```bash
uv run python tests/perf/bench_search.py
```

## 故障排查

运行日志位于 `~/.hwtransmib/hwtransmib.log`(滚动,最多 3 个备份)。打包版无控制台,遇到未处理异常会弹窗并提示该日志路径。

## 贡献

开发流程、测试与提交规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 项目结构

```
src/hwtransmib/
├── kernel/         # MIB 内核(纯 Python,无 Qt 依赖)
│   ├── model.py            # MibNode / NodeType / IndexSpec 领域模型
│   ├── mib_parser.py       # 封装 PySnmp MibBuilder + PySMI 宽松编译
│   ├── tree_builder.py     # 构建 OID 树 + 节点类型推断 + 索引提取
│   ├── oid_builder.py      # OID 构造引擎(复用 PySnmp 索引编码)
│   ├── search_index.py     # 名称/OID/描述模糊匹配(返回命中维度)
│   ├── string_templates.py # OctetString 模板存储(按列 OID 查询)
│   └── standard_mibs/      # 内置标准 MIB(SNMPv2-*/IF-MIB 等)
├── services/       # 应用服务层(编排)
├── persistence/    # 持久化层(JSON 原子读写 + 损坏备份)
└── ui/             # UI 层(PySide6)
    ├── main_window.py          # 主窗口(树/搜索/导入 + 详情区装配)
    ├── layout_persistence.py   # 列宽/splitter 持久化(无状态函数)
    ├── detail_panels.py        # 收藏/历史表交互(无状态函数 + 回调)
    ├── styles.py               # 全局 QSS 加载(变量化 + 深/浅主题)
    ├── icons.py                # SVG 图标加载(带缓存)
    ├── resources.py            # 资源路径解析(兼容 PyInstaller)
    └── resources/              # QSS / 主题配色 / SVG 图标 / 应用图标
```

四层单向依赖:UI → 服务 → 内核 → 持久化。内核层可脱离 GUI 独立测试。

## 打包发布

### 本地打包(macOS)

```bash
./build.sh                  # 产出 dist/HWTransMIB.app
```

### CI 自动构建(三平台)

打 tag 触发 GitHub Actions 自动构建 macOS/Windows/Linux 三个平台的单文件可执行程序,并发布到 Releases 页:

```bash
git tag -a v0.1.x -m "版本说明"
git push origin v0.1.x
```

用户从 [Releases](https://github.com/leezii/HWTransMIB/releases) 下载对应平台的压缩包,解压双击即可运行,无需安装 Python 或任何依赖。

## License

MIT
