# Fiber Studio release rules

- Current user instruction (2026-11-08): package the current fixes and publish the update. The user restarts the app themselves; do not restart or replace the running D: installation. Future edits remain source-stage unless a new build is requested.

- This is a Windows PyQt5 desktop application. Keep all analysis data local.
- User requests token-efficient maintenance: inspect and change only relevant code, reuse established context, and run focused checks for small changes. Keep mandatory release validation when packaging.
- User requirement (2026-11-08): no compressed/clipped controls in future releases. Before publishing changed layouts, run tests/test_layout_no_compression.py and relevant responsive tests, covering Chinese/English, narrow panels and larger fonts; inspect the affected rendered UI. Controls must wrap/reflow and increase height, never crop multi-line captions. Channel choices and display settings occupy separate rows. Mean/SEM colors are edited in Figure options / Curves, not standalone main-window buttons.

- Increment `fiberstudio/__init__.py::__version__` for every published change. Automatic updates compare numeric semantic versions.
- Build the portable distribution with `FiberStudio.spec`. Latest user branding request: all icons (EXE, window, taskbar, tray and header) use the supplied transparent logo; assets/logo.png and assets/logo-header.png contain that transparent version. Use a compact header with a small logo/title and the tagline to the title's right, aligned lower. Render from the high-resolution original at the actual screen pixel ratio. Show the palette label `blue-yellow` in both languages.
- Release validation policy (2026-12-13). Default to STANDARD for an unqualified packaging request. Review all changes since the last published local build, including pending edits from earlier turns. Choose the highest applicable tier and combine the affected checks. If the baseline or impact is uncertain, use FULL.
  - Always run focused tests for changed behavior and validate the final frozen EXE at default scale with --self-check (startup, demo input, computation, export and project round-trip). Keep numeric correctness and data integrity tests for affected algorithms and project formats. Never substitute a source run for frozen validation.
  - QUICK for isolated text, documentation or cosmetic fixes with no workflow changes. Use the common checks only, plus the layout requirements above if applicable.
  - STANDARD adds --workflow-check for analysis, file selection, plotting interactions, export workflows or project handling, --pretreat-check for preprocessing, its imports, stages, events or previews, and --update-check for updater, restart, tray, feed or installation changes. Include all affected paths for shared code. Test legacy projects when changing persistence.
  - FULL runs all four frozen checks and broad source regression tests for major releases, architectural changes, shared algorithm or data integrity changes, packaging/dependency changes, or on explicit request. Run FULL at least every fourth published build (at most three consecutive non-full releases). Count from the last documented full pass, starting with 0.6.20.
  - Reuse passing source tests only for unchanged code, dependencies, tests and environment with recorded evidence. Avoid duplicate screenshots and unrelated manual checks. Use separate new output and configuration folders per frozen check. Record tier, scope, run and omitted checks with reasons, results and durations in the release validation log before publishing. Block publication on failures or missing required results. Keep ZIP integrity verification, feed hashing and installation backup rules for all tiers.
- The user explicitly requires scaling checks only when they ask: do not automatically run `--layout-check` or repeat checks at 125%, 150%, 175%, or other DPI scales. Only run scaling/layout-scale checks upon an explicit user request.
- The one-time comprehensive 100%, 125%, 150%, 175% Chinese/English layout sweep requested after 0.6.2 was completed for 0.6.4 (see work/frozen-v064/results.json and exact-scale reports). Do not repeat scale sweeps for later builds unless the user asks again.
- Publish with `tools/publish_release.py <portable-folder>` after validation. It creates the versioned ZIP and atomically publishes `FiberStudio_updates.json` in the configured local release directory. Never publish a manifest before the ZIP is complete and verified.
- Keep `assets/update_sources.json` pointing at the stable local release feed. The tray's **Restart Fiber Studio** checks that feed automatically; do not reintroduce a manual-exe picker.
- Preserve the fixed installation path specified in LOCAL.private.md. Back up the entire previous folder after exit and restore the session. Never replace a running installation or delete user data.

- Layout regressions to retain: test wrapped text using its rendered height (not just widget bounds), verify table/status/action regions remain disjoint in short windows, and test interactive controls stay hittable after page switches and splitter resizing. Region plot save actions use native toolbar icons; table copy/CSV controls belong to the Result table page only.

- Label regression checks must include an upper bound on text height after narrow→wide resizing, across all Data pretreatment sidebar pages; do not use QLabel.heightForWidth to derive a minimum height that feeds back into that same calculation. Result-page switching must settle wrapped controls before the first canvas draw; keep regression coverage for transient overlap and repeated redraws.

## 接手与交付

1. 先读 [交接](HANDOVER.md)、[模块](PROJECT.md) 和 [决策](DECISIONS.md)。本地有 LOCAL.private.md 时再读本地约定，不向公开文档复制个人信息。
2. 动手前检查目标目录和未交付修改，保留备份。用户逐次确认后才更新应用版本。发布到 GitHub 需要单独的明确请求。历史指令不构成本次发布许可。
3. 每次修改完成前维护 HANDOVER 的验证记录和遗留问题。新增行为补测试，说明测试覆盖的需求。架构、迁移流程、决策、用户操作改变时分别更新对应文件。新增界面检查中英文。检查自动生成区之外的文字，禁止凭测试名称推断测试通过。
4. 在项目根目录运行 `python sync_docs.py`，再运行 `python sync_docs.py --check`。打包入口也会同步。只在自动生成标记之外写手工内容。更新日志按下方项目约定维护。
5. 交付时分别说明源码、运行中版本、安装包和远端状态。检查发布文件清单，排除真实邮箱、凭据、私有路径和用户数据。

FiberStudio 维护两份 CHANGELOG 的待发布段。正式发布时将对应内容移到同版本、同日期的小节，保留历史条目。发布验证要求见上文。

每次更新在 HANDOVER.md 的“回归范围”填写新版本号与功能对应的测试文件，并记录实际结果。脚本验证引用是否存在，不能代替执行测试。

<!-- sync:start -->
当前源码 v0.6.25 · 2026-12-23 · [版本变化](CHANGELOG.md) · [交接状态](HANDOVER.md)
<!-- sync:end -->
