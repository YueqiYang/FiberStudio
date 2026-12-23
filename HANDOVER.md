# FiberStudio 交接

- 若下方列出待发布项目，其内容来自中文更新记录，尚不能视为已安装功能。打包前核对英文记录、源码差异和最后一次完整验证记录。
- 预处理改动重点检查当前文件、勾选文件和全部通道三种范围，验证区间复制、背景均值、漂白与运动矫正。布局变动按 AGENTS 进行双语检查。
- 冻结程序验证记录见 VALIDATION.md。正式发布按 AGENTS 选择验证级别并查阅 VALIDATION.md。无法确定基线时按 FULL 执行。

- 2026-12-18 更新排查：旧版准备 0.6.23 时，解压后目录改名出现 WinError 5。单独建立缓存并逐个核验后，更新器已能复用。便携目录改名同样报 WinError 5。退出旧版并完整备份后，逐文件安装 0.6.23，已核验 1825 个文件和快捷方式。后续需覆盖便携版切换时的拒绝访问和回滚测试。后续为 updating.prepare_update 补充改名失败回退测试，校验完成前不能写 installed.json。

## 回归范围 0.6.26

- 频谱算法、跨文件配对、项目恢复、弹窗及频段功率 — `tests/test_spectral.py`、`tests/test_spectral_ui.py`

## 回归范围 0.6.25

- 48 项源码测试和四项打包程序自检通过，已检查中英文范围菜单。

- 预处理范围与曲线加工 — `tests/test_preprocess_scope_menu.py`、`tests/test_processing_file_prompt.py`、`tests/test_multi_preview.py`

## 回归范围 0.6.24

- 公式与结果类型 — `tests/test_fixed_exponential.py`、`tests/test_bleach_fixed_parameters.py`、`tests/test_multi_preview.py`

## 回归范围 0.6.23

- 外观和线宽 — `tests/test_appearance.py`
- 预处理范围 — `tests/test_preprocess_scope_menu.py`、`tests/test_pretreat_scope.py`
- 布局 — `tests/test_layout_no_compression.py`
- 项目与更新 — `tests/test_portable_project.py`、`tests/test_updating.py`
- 文档自动维护 — `tests/test_docs_sync.py`

- 0.6.23 已完成四项冻结程序测试和源码回归。0.6.24 已复查中英文结果类型下拉框，50 项回归和四项程序自检通过。

<!-- sync:start -->
## 当前源码 v0.6.26 · 2026-12-23

- 三种实验模式新增频谱分析，支持 FFT、Welch、Multitaper、短时傅里叶变换、Morlet 小波、相干性、交叉谱、相位差及小波相干性。
- 支持多区间、按动物 ID 配对、对照差值和频段统计。可导出频谱和时频矩阵，频段功率可在独立分析窗口打开。
<!-- sync:end -->
