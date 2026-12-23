# 迁移 FiberStudio

1. 区分源码、便携安装目录、更新目录和实验数据。退出程序后分别备份项目、原始记录、检查点和旧安装。迁移时尽量保留项目与数据的相对路径。
2. 在独立环境按 requirements.txt 安装依赖，构建环境参考 requirements-build-lock.txt。运行 `python main.py`，用 demo 验证导入、预处理、对齐、导出和项目重开。
3. 核对 assets/update_sources.json 中 manifest_path 与 portable_path，新机填写本机清单文件与安装目录。不要把原机器绝对路径提交到公开仓库。
4. 打包前核对 AGENTS.md、VALIDATION.md 与冻结程序测试。退出旧程序后将旧安装整体备份，切换目录并验证会话恢复。失败时恢复备份，不覆盖实验数据。

<!-- sync:start -->
当前源码 v0.6.26 · 2026-12-23 · [版本变化](CHANGELOG.md) · [交接状态](HANDOVER.md)
<!-- sync:end -->
