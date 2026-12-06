# 贡献指南

## 环境

```bash
uv sync --extra dev      # 安装依赖(含 pytest / ruff / mypy / pyinstaller)
uv run pre-commit install  # 可选:安装本地提交前钩子(ruff + mypy)
```

## 开发流程

1. **先写测试**:新增功能或修复缺陷前,先补能复现问题的失败测试。
2. **再写实现**:让测试转绿,避免顺手改动无关代码。
3. **本地检查**(提交前必须全部通过):

   ```bash
   uv run pytest
   uv run ruff check src tests
   uv run mypy
   ```

4. **提交信息**:使用 `feat:` / `fix:` / `test:` / `refactor:` / `docs:` / `chore:` 前缀,正文说明动机与行为变化。

## 约定

- 四层单向依赖:UI → 服务 → 内核 → 持久化;内核层(`kernel/`)不得依赖 Qt。
- 新增非 `.py` 随包数据时,必须同步 `pyproject.toml` 的 `force-include` 与
  `hwtransmib.spec` 的 `datas`(`tests/test_packaging.py` 会拦截遗漏)。
- 修改版本号/打 tag 属于发布动作,由维护者在发布时统一处理。
- 运行日志位于 `~/.hwtransmib/hwtransmib.log`;调试打包问题时先看该文件。
