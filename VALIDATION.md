# 0.6.26 · 2026-12-23

- 567 collected tests covered across batches and focused reruns. The first combined run stopped in the recent menu test (a mock targeted the wrong window). Updated the empty-window fixture and checked project preservation independently. Rechecked plot titles, checkpoint decoding, missing input types, navigation and fitting mocks.
- Simulated PSD, wavelet, coherence, matrix and WTC plots, animal pairing, skipped IDs, session restore, popup and derived channel alignment. English narrow view with 16 px UI and Chinese previews.
- Frozen self, workflow, update and pretreatment checks passed (51.0, 50.0, 11.3 and 132.1 seconds). Pretreatment check includes spectral calculation on demo data.

# 0.6.25 · 2026-12-23

- 48 tests passed in 233.82 s for preprocessing scopes, file prompts, tabs, previews and layout. Reviewed Chinese and English scope menus at 960 px with 16 px fonts.
- Frozen self, workflow, update and pretreatment checks passed (34.2, 27.6, 10.4 and 140.3 seconds).

# 0.6.24 · 2026-12-22

- STANDARD, plus updater check. All four frozen checks passed. Self 37.7 s, workflow 28.6 s, update 11.9 s, pretreatment 147.6 s. No DPI sweep requested.
- 50 source tests passed in 197.45 s including kinetics, bleaching, responsive layouts, multi-channel preview and documentation. Checked both result selectors in English and Chinese at 960 px with 16 px fonts. Reused 0.6.23 checks for unchanged processing algorithms.

# 0.6.23 · 2026-12-18

- FULL for shared plot styles, pretreatment scope, documentation and packaging. No additional DPI sweep requested.
- Source UI and processing tests initially passed 86/88 in 216.45 s. Two mean plot fixtures lacked display_name. Switched to ChannelResult and reran all 19 display tests successfully in 1.48 s without changing the assertions.
- Core, persistence, file isolation and updater checks passed 45/45 in 34.03 s. Correlation and raw export checks passed 7/7 in 17.55 s. Reviewed dark appearance, settings and English pretreatment. Long result-type formulas can be partially visible in the closed selector.
- Frozen EXE at default scale, isolated profiles and outputs. Self 49.6 s, workflow 47.6 s, update 10.1 s and pretreatment 147.0 s returned zero. See work/frozen-v0623-verified/results.json.
- Documentation checks include version drift, preservation of manual notes, test references and private data. No installation replacement.

# 0.6.22 · 2026-12-14
- FULL. Shared plotting, adaptive file and table layout, event interactions and signal analysis. All four frozen checks included. No DPI sweep requested.
- 40 regression tests passed in 172.84 s, 15 correlation tests in 59.03 s. Repeated two language cases after changing the English title (14.12 s). Constrained layout warnings treated as errors. Reviewed narrow and English region screenshots.
- First workflow check expected a fixed column width. Updated to display the events page and check every column against the header and cell content, retaining manual resize checks. Rebuilt and reran all checks.
- Final EXE self 52.8 s, workflow 50.3 s, update 11.2 s, pretreatment 160.0 s. All returned zero. See work/frozen-v0622-verified/results.json.

# 0.6.21 · 2026-12-13
- FULL. New signal algorithms, video dependency, event handling and batch workflows. No required checks omitted. No DPI sweep requested.
- Regression suite 72 passed (215.47 s, two constrained-layout warnings in existing aligned analysis). Targeted 13 passed (41.14 s, overlapping cases), final trace suite 6 passed (14.19 s). Chinese and English narrow screenshots reviewed.
- Synthetic constant-rate MJPEG video, original and added events, frame seeking, link removal, table fixtures, QC PDF and baseline SD thresholds tested. Real vendor exports and variable-rate videos not validated.
- Frozen self 49.9 s including OpenCV 4.12 decoder, workflow 46.2 s, update 11.3 s, pretreatment 101.8 s. All returned zero. See work/frozen-v0621-final/results.json.

# Fiber Studio 0.6.17 发布验证 · 2026-12-07

- 16 项导入、身份信息、事件编辑与手动事件传递检查通过。新增针对单文件／多文件转入、事件附表过滤和普通 events 文件名保留的覆盖；额外 2 项确认直接导入附表不会新增信号文件。
- 分通道及多通道 Cursor 新增事件入口均验证精确秒值、默认采样间隔和 Events 表同步；实际菜单截图见 work/preview-channel-event-menu-v0617/cursor-menu.png。
- 最终程序四项检查全部通过，见 work/frozen-v0617-verified/results.json：self-check 42.4 秒、workflow-check 40.2 秒、update-check 10.6 秒、pretreat-check 100.0 秒。
- 事件附表仍作为导出附件保留；分析从信号文件的配套记录还原手动事件，不将附表误当荧光数据。未更改原始 CSV 或界面布局，未重复 DPI 扫描。

# Fiber Studio 0.6.16 发布验证 · 2026-12-02

- 27 项核心源码回归通过，覆盖拟合缓存、FFT 与直接算法一致性、缺失数据、恢复点完整性、后台项目读写、并行漂白、布局和页面切换。
- 6 项弹窗专项检查通过：单组 X/Y 轴、多个并行弹窗、共享 X 范围与 Cursor、独立 Y 范围/样式、原位置右键恢复、刷新与关闭生命周期、热图色板/CSV 标签和时间单位同步。
- 相关导航、Cursor、多通道和轴标题检查通过（44 项）；100%/125%/150%/175%/200% 缩放检查每档 39 项通过，额外布局与标签检查 20 项通过。缩放截图按中英文和 1920×1080 物理画面空间检查；未测试实体显示器间拖动。
- 最终打包程序报告：work/frozen-v0616-verified/results.json。self-check 27.3 秒、workflow-check 26.0 秒、update-check 9.7 秒、pretreat-check 100.7 秒，全部通过。workflow-check 同时验证打包程序中的单子图弹窗与修改恢复。
- 实际弹窗及 Cursor 截图：work/preview-subplot-v0616。预处理高缩放保留图表高度，底部时间滑块固定。
- 自动恢复记录改为共享数据块，需保留同目录 `_blobs`；正式保存的项目 JSON 仍自包含。仅界面显示抽点，拟合仍使用原采样；未宣称整体软件达到统一提速倍数。

# Fiber Studio 0.6.15 发布验证 · 2026-11-25

- 52 项针对性源码回归通过，覆盖事件编辑、精确时间、项目恢复和导出再导入、RWD/Inper、文件右键菜单、完整 Code 名称、自动色阶值、中英文版本说明、轴标题换行、通道颜色继承、相关矩阵布局、多脑区快捷键和中英文布局。
- 已检查实际 Events 页及中英文新增事件弹窗、轴标题换行与六通道矩阵截图，见 work/preview-event-editor、work/preview-wrapped-axis-labels.png、work/preview-matrix-labels。
- 最终程序报告：work/frozen-v0615-release/results.json，四项全部通过：self-check 23.5 秒、workflow-check 21.6 秒、update-check 8.2 秒、pretreat-check 105.0 秒；随后发布。
- 保留原始 CSV；事件变更随项目及导出保存。已有拟合不自动重算，需要重新拟合才能按新事件应用排除窗口。旧项目无来源标记的通用默认蓝色按通道颜色迁移。
- 未重复 DPI 扫描，未替换运行中的安装目录。

# Fiber Studio 0.6.14 发布验证 · 2026-11-25

- 45 项当前核心源码回归通过，覆盖内嵌数据脱离原 CSV 恢复、同步／后台项目读写、Code 多选、区间显示、ZIP 校验与更新交接、版本说明、均值／SEM 配色、独立透明度预览及轴双击编辑。
- 多脑区显示与布局检查分组 18 项通过（17＋1），覆盖一／二／三图切换、半宽文件选择、显示选择保存、移除图外内层纵向滚动容器，以及中英文和较大字体；工具栏自身的横向滚动保留。
- 已检查实际中英文多脑区预览和版本说明截图，见 work/preview-region-visibility、work/preview-release-notes-v0614.png。
- 最终打包程序检查报告：work/frozen-v0614-verified/results.json。四项全部通过：self-check 42.9 秒、workflow-check 39.5 秒、update-check 8.3 秒、pretreat-check 107.3 秒；随后发布 ZIP 和更新源。
- 计算中的线程不跨版本迁移，更新需等待计算结束；保留未保存项目数据与已完成结果。旧项目缺少内嵌数据时仍需源文件。
- 更新旧端到端测试：轴标题双击现在验证文字编辑，时间格式通过单位选项切换，保持 hh:mm:ss 与 Cursor 规范秒值检查。
- 未重复 DPI 扫描，未替换运行中的软件。先前暂停的项目加载失败问题未展开处理。

# Fiber Studio 0.6.13 发布验证 · 2026-11-19

- 101 项针对性源码回归分组通过（72＋29），覆盖底部滑块、三子页与区间交互、Cursor 布局、身份列、多指标导入、目录命名导出、文件范围和中英文布局。首次组合运行等待过久，中止后按组独立验证。
- 最终便携程序四项检查全部通过：self-check 35.0 秒、workflow-check 34.1 秒、update-check 8.1 秒、pretreat-check 89.3 秒；独立输出和配置目录见 work/frozen-v0613-release/results.json。
- 检查中文及英文窄面板、较大字体实际截图，见 work/preview-channel-tabs；背景扣除合并页、共享通道区、固定操作区与底部时间滑块均已检查。
- 更新端到端检查，使区间交互按当前子页可见性验证；保留区间颜色区分、点击、拖动与数值断言。
- 未重复 DPI 扫描，未替换运行中的安装目录。之前暂停的项目加载失败问题未继续处理；计算前恢复点等待未宣称解决。

# Fiber Studio 0.6.12 发布验证 · 2026-11-18

- 80 项针对性源码回归通过，覆盖预处理子页、固定操作区、处理取消、Ctrl 拖选、重叠处理、编号与 Delete、文件切换隔离、未勾选当前文件提示、身份信息转入两种分析模式、滑块原始范围，以及中英文窄面板和较大字体的标签布局。
- 已复现并修复：通道已自动选中时，文件切换未触发参数加载；共享时间轴前段 NaN 导致滑块无法回到原始起点；预处理转入分析丢失动物／session／条件。
- 实际 Qt 鼠标／按键测试与提示框分支测试通过；检查 work/preview-channel-tabs、work/preview-interval-gestures 的受影响页面截图，长路径提示已换行。
- 调整端到端检查，在对应子页检查区间阴影选择优先级；不再沿用单页布局的点击假设。
- 最终便携版报告：work/frozen-v0612-release/results.json。四项发布检查通过后发布 ZIP 与更新源。
- 未重复 DPI 档位扫描，未替换运行中的安装目录。计算前恢复点保存仍可能等待，本版未宣称已解决此项。

# Fiber Studio 0.6.11 发布验证 · 2026-11-18

- 101 项针对性源码回归通过：RWD 导入与目录命名、同名文件独立信息及 TXT 导出、导出文件范围、事件显示、通道同步、滚轮路由、漂白拟合缩放、大项目后台读写、Heatmap 保存菜单、图例与中英文响应式布局。
- 两项英文窄面板测试产生 Matplotlib constrained_layout 尺寸警告，测试断言通过；不将其表述为所有图形、所有尺寸均无显示问题。
- 已检查中英文分通道、多通道预览、文件信息和 RWD 导入截图，保存在 work/preview-v0611。
- 发布前更新旧端到端检查中的通道选择与导出交互规则，使其验证本版新要求。
- 最终 Windows 程序检查报告：work/frozen-v0611-final/results.json。四项检查全部通过后才发布更新源。
- 计算开始前的恢复点仍同步生成，长记录可能等待；本版未宣称解决这项等待或达到十倍提速。
- 未进行额外 DPI 扫描；不替换运行中的安装目录。

# Fiber Studio 0.6.10 发布验证 · 2026-11-10

- 本次发布源码针对性回归 57 项通过：Inper、项目结果恢复、Ratio 导出、原始信号分图、动力学百分比边界、漂白参数、布局及项目保存。
- Inper 实际文件读取 63,610 点、6 信号、33 事件，约 10 Hz；单文件多 trial、多文件对齐及预处理数据流验证通过。首30行无Marker的预览边界已覆盖。
- 实际导出 CSV 中8列 Ratio 指标再次导出，全部有效值与缺失位置一致；非正参考区间不补零。
- 已查看 Inper 导入窗口、原始信号首尾通道滚动及页签箭头截图。
- 双指数漂白优化保留全部拟合点、稳健损失和多起点；长记录测试约1.3倍提速，最大曲线差异约1.5e-9，未达到10倍。
- 最终程序四项发布检查报告：work/frozen-v0610-final/results.json。全部通过后发布更新源。
- 未重复系统 DPI 扫描；不替换运行中的 D 盘目录，由用户自行重启更新。

此前版本验证记录：

# Fiber Studio 0.6.9 发布验证 · 2026-11-09

- 相关源码回归 69 项通过：最近项目、日志保存与翻译、异常记录、项目保存及多窗口、标签高度、表单对齐、页面切换、布局防压缩和 Cursor 时间显示。
- 已查看处理记录、对齐时间设置和条件比较等相关页面截图；切换对齐页首帧不重叠，避免反复重绘。
- 使用现有会话测试分析页中英文切换，未复现闪退，无捕获异常；防重入与异常日志用于后续定位，不代表已确认原始闪退根因。
- 最终 exe 发布检查报告：work/frozen-v069-final/results.json。四项全部通过后才发布更新源。
- 未重复系统 DPI 扫描，不替换运行中的 D 盘目录；由用户自行重启更新。

此前版本验证记录：

# Fiber Studio 0.6.8 发布验证 · 2026-11-09

- 全套源码测试：323 项通过。随后独立 Ratio/F0、文档与相关页面的最新针对性检查 15 项通过；布局/参数/响应式专项 40 项通过。
- 全流程截图 147 张：中英文常规窗口，英文大字体窄窗口；覆盖导入、预处理侧栏与各页、曲线加工、两种对齐模式、热图和四类分析。布局扫描未发现同层控件重叠或说明文字高度不足。报告 work/audit-v068-final/issues.json，截图按页集中审阅。
- 另检查 Fix 数值框、Apply intervals 按钮和中英文帮助文档补充截图，位于 work/audit-v068-supplement。
- 新建独立 Ratio 的第三步不再依赖第四步 F0 窗口；验证 F0 越界及 CH1/CH2 参考有效性不同的情形。
- README 中英文分离、分栏表格和目录、更新记录；软件按界面语言加载，正文完整性及本地链接文件存在检查通过。
- 最终 exe 四项检查报告：work/frozen-v068/results.json。全部通过后才发布更新源。
- 未重复系统 DPI 扫描；不替换运行中的 D 盘目录，由用户自行重启更新。

此前版本验证记录：

# Fiber Studio 0.6.7 发布验证 · 2026-11-08

- 修复多脑区关系时间控件被旧滚动容器重新定位的问题；开始／结束时间独立表单行。
- 中英文、窄窗口、页面切换及点击命中回归检查共 9 项通过。
- CSV 保存、PNG/SVG/PDF 图片保存、Cursor 标签及相关流程检查共 34 项通过。
- 已查看新版脑区分析界面，三图均有独立保存按钮，表格 CSV 保存按钮单独占行。
- 最终 exe 的发布检查报告位于 work/frozen-v067/results.json；全部通过后才发布更新源。
- 未重复系统 DPI 扫描，不替换正在运行的安装目录；由用户自行重启更新。

此前版本验证记录：

# Fiber Studio 0.6.6 发布验证 · 2026-11-08

- 通道栏、Mean/SEM 编辑和防压缩检查 16 项通过；拟合参数、区间切换、全选及导出命名检查 19 项通过。
- 最终 Windows exe 的 self-check、workflow-check、update-check、pretreat-check 全部通过，报告位于 work/frozen-v066/results.json。
- 已查看对齐均值界面截图，通道选择和显示设置分行；延续已有布局检查，本次未重复系统 DPI 扫描。
- 新增可固定漂白拟合与动力学拟合参数；动力学三类分析分别展示结果；通道选择自动换行并支持全选／清空；归一化导出名称移除多余 processed 标记。
- 由用户通过重启 Fiber Studio 安装更新，不替换正在运行的安装目录。

此前版本验证记录：

# Fiber Studio 0.6.5 发布验证 · 2026-11-08

- 自动测试首轮 285 项：280 项通过；5 项旧界面名称／页数／通道选择规则的断言更新后均复验通过。新增 Mean／SEM 界面配色与保存测试亦通过。
- 最终 Windows exe：`--self-check`、`--workflow-check`、`--update-check`、`--pretreat-check` 均退出 0；报告位于本工作区 `work/frozen-v065-final/results.json`。
- 覆盖：单文件与多文件分析、四步预处理、Ratio 依赖更新、分通道及分分析项目区间、Cursor／阴影拖动、曲线加工、统计、交叉相关三栏预览、项目恢复、CSV／PNG／SVG／PDF 导出及更新校验。
- 图例颜色在重绘与导出前同步；Mean、SEM 可独立显示及选色，配色随项目保存。已检查最终 exe 的对齐均值界面截图。
- 导入通道勾选约束原始预览；通道选项换行；参数栏可收起；坐标轴滚轮缩放不再滚动外层页面。
- 延续 0.6.4 已完成的多档 DPI 检查；本次按用户要求未重复各 DPI 档位扫描。
- 不修改正在运行的安装目录。发布至本地更新源后，由用户通过“重启 Fiber Studio”完成安装及工作区恢复。

---

# 初版验证记录

版本：Fiber Studio 0.5.8，Windows x64。

- 159 项自动测试通过，覆盖分析、导入、Marker 范围语法、热图行名、平均图结构与更新校验。
- 独立构建环境运行整套界面流程通过。
- 最终便携版 `FiberStudio.exe --self-check ...` 完成，退出码 0。
- exe 单文件模式：2 个信号 × ΔF/F0／z-score，共 4 个结果通道，每通道 10 个 trials，无质量警告。
- exe 多文件模式：5 只模拟动物 × 2 个脑区，共 2 个结果通道，无质量警告。
- exe 中英文切换、原始信号定位、项目重新载入、修改参数后禁止导出过期结果均通过。
- exe 成功生成 PNG、SVG、PDF 平均曲线和热图，并导出 CSV 矩阵、统计、元数据与 JSON 参数。
- 已检查最终 exe 产生的中文／英文界面截图及图像预览。
- 界面修订：中性暖灰布局、紧凑工具栏、左侧数据列／参数标签、固定模式切换、低饱和图表配色；重新验证界面流程与导出。
- 0.2 显示修订：独立界面／图表字号、三个可拖动分隔条、工具栏横向溢出处理；检查小窗口与外接屏尺寸、字号变更不改变分析结果、显示偏好与项目布局恢复。
- 最终 exe 在模拟 DPR=1.0 和 DPR=1.5 下各检查 1280×720、1000×650、1920×1080 等逻辑窗口尺寸及多组字号；检查工具栏不竖排、绘图区保留最小高度、事件表不被父面板裁切。
- 0.2 重启修订：检查恢复工作区所用的启动参数和状态文件；模拟启动失败保留旧窗口，模拟启动成功关闭旧窗口，并保留重算标记。测试不会实际启动任意外部 exe。
- 已检查最终 exe 产生的 150% 界面与显示设置截图。测试环境没有实际双显示器来回移动窗口，真实跨屏切换仍需用户现场确认。
- 通道回归：在一个文件中取消某通道后，同名分析通道选择同步到五个文件；仅产生所选通道结果。切换原始预览通道不改变结果或分析选择。
- 导出回归：仅 CSV 时只生成三个数据 CSV；仅图片时只生成平均图／热图；仅设置记录时才生成 analysis.json、view.json 和 warnings.txt。
- 事件回归：单文件 Marker 按列排列；勾选和点击信息后横纵轴范围保持不变，保留同一 Matplotlib Axes 对象以维持现有缩放导航。
- 文件夹回归：名称、大小写、格式、子文件夹和排除词筛选；有效文件批量导入，坏文件跳过并报告。
- 色板与语言回归：Jet／蓝黄色板及图标预览可用；切换英文后空结果提示为英文。
- Logo 原图副本与用户文件 SHA256 一致；Qt 应用图标及 Windows exe 图标使用该图。
- 0.2.1：替换为新版 Mint-glowing mouse Logo；移除标题旁 Logo；色板名称在中英文界面统一为 `blue-yellow`，保留原有颜色映射和渐变预览。
- 0.3：托盘“重启 Fiber Studio”自动检测本机发布清单并准备新版；检查损坏包／启动失败保留当前窗口、工作区传递及已安装新版重定向。测试用假程序文件不会执行。

演示和验证使用人工生成数据，不包含用户真实实验记录。尚未与用户的代表性真实记录逐项比对。本版包含漂白／运动矫正、平滑和区间统计，尚未加入显著性检验。

直接运行依赖在 `requirements.txt` 中固定；本次完整构建环境见 `requirements-build-lock.txt`。

- 0.4：数据预览置前；事件表仅在原始页，色板仅在热图页；导出选项位于分析参数末尾。
- 0.4：结果与原始预览均直接勾选通道，多结果并排；平均图取消 N 子图。热图行名仅用试次编号或动物名，CSV 元数据保留事件信息。
- 0.4：紧凑可拖动事件列、Marker 范围输入、两种模式选择事件均保留原 Axes 与横纵轴范围；点击后数字滚轮和禁用选择框滚轮通过界面检查。
- 0.4：替换为 photometry-morandi-deeper Logo，原图 SHA256 一致。

- 0.4.1：“保存选项”独立为第三个侧栏标签页；平均图上下排列；原生 Qt 拖放事件调整通道顺序，项目／重启工作区保存顺序。
- 0.4.1：导出时间可选 ms／s／min／h，矩阵、统计、元数据及图片横轴同步换算；测试确认输入时间、信号、统计数值不变，默认秒格式兼容原版本。

- 0.4.2：结果信号控件移入平均图／热图页，位于页签导航下方；检查五次跨页切换，导航栏纵向位置保持不变。

- 0.4.2：切换语言时同步刷新已生成的分析完成日志；完成提示、无警告和状态栏警告数量使用所选语言。exe 中嵌入的最大尺寸图标与用户 Logo 缩放后逐像素核对。

- 0.4.3：更新后退出旧进程，再切换固定安装目录并从原位置恢复工作区。检查完整备份、复制失败不修改旧入口、切换失败回滚、重叠路径及降级拒绝；打包程序检查固定位置更新计划和会话交接，不执行伪造测试 exe。

- 0.4.3：在隔离的工作区目录中实际执行新版 exe 更新助手，完成目录切换、启动固定入口、保留旧目录备份，整个流程退出码 0；未以该测试修改用户 D 盘目录。

- 0.5.0：新增独立数据预处理工作区：批量 CSV/TXT/XLSX、脑区内配对、原始均值拖选、多个拟合区间、独立配置／模板复制、阶段预览、后台处理／取消、项目／重启恢复。
- 0.5.0：公式检查包括扣 Offset、加法／乘法单指数已知真值、Ratio、事件排除后的稳健回归与差分、基线 dF/F 样本 SD 的 Z-score；覆盖全部五种漂白模型、缺失保留、跨脑区拒绝、均值独立重算和 CSV 单位转换。
- 0.5.0：`--pretreat-check` 在实际 Qt 画布上拖动选择均值区间，并验证多段拟合、F0 选区、默认配对、批量数据独立设置、模板均值重算、中英文、项目恢复、CSV/PNG/JSON 和过期结果导出阻止。

- 0.5.0：新增归一化后时间窗均值／SG／零相位低通和保留事件转换的降采样；核对加工结果进入统计及CSV，原始校准均值不受影响。
- 0.5.0：指定绝对／事件相对区间的极值时间、SD／SEM、正负AUC、缺失／长中断及单点退化情况均有公式测试；界面检查拖选、单事件统计、Ctrl+C、项目统计恢复和普通导出不含统计表。

- 0.5.5：RWD 参数首行／第二行表头、空 Events、毫秒小数保留、脑区配对、CSV/TXT 多编码及 XLSX；导入窗口表头与数据起始行、列映射、批次复用及项目读取设置恢复检查。验证使用按截图结构生成的合成数据，未获取真实 RWD 文件。

- 0.5.5：Windows 安装根目录被占用时逐项切换程序文件，完整备份并在失败时回滚；真实无删除共享目录句柄验证。RWD 导入默认复用 A1 Channels 的 ChanelColor／ChannelColor，仅用于预览，透明／无效值保持默认，不读取事件颜色。

- 0.5.5：RWD Events 支持 name*instance*0／1 文本与同格分号分隔；开始／结束仅保留首次时间，同名重复事件与同点多标签分别保留。名称显示在事件表和统计中，内部编码按 A1 声明顺序映射；原始标记保留为 Events_RWD 随预处理 CSV 导出，降采样默认保留所有文本标记行。非 RWD 数字事件规则不变。

- 0.5.5：预览图鼠标位于横轴／纵轴及刻度区域时，滚轮仅缩放对应轴；向上放大，向下缩小，以鼠标位置为中心。右键或中键拖动平移，左键仍用于原始区间选择。进入拖选、选区完成及同文件重绘保留用户视野；切换文件恢复全图，切换通道保留时间范围。工具栏 Home 可恢复全图，Pan 模式关闭后可继续拖选。

- 0.5.5：坐标轴滚轮以鼠标所在位置为中心缩放；下方时间滚动条和每个子图右侧纵向滚动条移动当前视野。选择原始区间时仍支持轴缩放、右键平移与视野条移动。
- 0.5.5：原始参数未确认前仅显示 Raw；①确认勾选文件／通道的 Offset 和 Fitting Baseline，②独立执行漂白矫正，③检查后执行 Motion／Ratio 和所勾选的归一化。第三步复用第二步，不重拟合漂白；漂白参数修改后须重做第二步，Motion 参数修改保留漂白结果。阶段状态随项目保存，打开后只重算已完成的阶段。
- 0.5.5：非 PLS 模型隐藏 PLS 控件；“New bleaching fit interval”是向上方同一列表添加漂白拟合区间的输入方式，不是运动拟合区间。导入后自动收起模式／文件面板，可手动展开，再用上下分隔条调整大小。

- 0.5.5：标题改为透明大Logo在左、名称与副标题上下排列；独立透明头图为 assets/logo-header.png，生成提示词为 assets/logo-header-prompt.txt，exe／托盘原图保持为 assets/logo.png。
- 0.5.5：预处理参数改为纵向表单，避免长标签与输入框挤占；顶部“编辑通道”可直接切换参数对象。拖选时锁定编辑／预览通道，切换编辑通道取消未完成的拖选。
- 0.5.5：Offset、Fitting Baseline 和漂白区间支持 Apply intervals to / Reuse intervals from，仅共享时间，各通道独立计算均值。Offset、Baseline、漂白采用不同阴影；点击名称或漂白区间／编号显示边界，拖边缘改一侧，拖中间整体移动。
- 0.5.5：Ratio 可选在470原通道上处理，或建立独立 CHxx-Ratio（可指定名称）。独立通道取同脑区漂白后470÷410，原470保留荧光；Ratio保留来源关系，来源参数改变时旧数据失效，在来源重新确认计算后自动更新。新Ratio在步骤③首次创建，之后可编辑独立的Offset、Baseline和漂白参数，参与曲线加工、统计、导出和项目恢复。仅选择Ratio时，上游通道作为内部依赖计算，默认CSV不额外导出未选择通道的最终信号。
- 0.5.5：Ratio与关闭Motion时，运动拟合排除项置灰且不适用；排除时间仅在有效运动拟合排除或漂白排除启用时可编辑。常数C的固定选项增加公式说明，与F0区间分开。

- 0.5.5：预览工具栏的平移／缩放按钮启用时显示灰底，再点退出；各区间拖选按钮也显示选中状态，再点同一按钮取消等待拖选。


- 0.5.6：Cursor 0–9上下限、鼠标召回、横向通道归属、真实鼠标拖动、菜单单次赋值、统计持续绑定、事件相对换算及项目恢复检查。
- 0.5.6：检查缩放、视野历史Ctrl+Z／Ctrl+Shift+Z、优化Y范围、复制图像、保存快捷键、双击时间标题、右键Set Position、数值与时分秒解析；显示单位切换保留原始秒数。
- 0.5.6：区间选中后点击空白取消手柄，保持已填时间不变。

- 0.5.6 最终便携版：10 项端到端检查通过；普通布局覆盖100%、125%、150%、175%，预处理交互覆盖100%、150%、175%。自动模拟缩放不代表已验证不同实体显示器之间的动态DPI切换。

- 0.5.7：预处理完成及同文件刷新保留编辑通道和独立预览通道，避免自动跳回首通道。点击左侧漂白拟合区间，选中右侧对应阴影并显示边界手柄，保留视野和区间数值；原有点击空白取消选中继续有效。

- 0.5.7：预览图例可拖动，拖动时与区间选择／Cursor互斥；预处理同通道重绘保留图例位置。Offset和Fitting Baseline可点击阴影内部选中；其名称与纵向Cursor编号／时间移至绘图区上方留白，漂白区间编号仍居中。切换通道不再因未编辑字段的显示精度舍入而使结果失效。

- 0.5.7 最终便携版：155项自动测试与10项端到端检查通过；普通布局覆盖100%、125%、150%、175%，预处理新交互覆盖100%、150%、175%。

- 0.5.8：修复“应用列映射”重新初始化通道设置的问题。按钮改名“应用列与时间单位”；未改列／单位时保留完整设置、计算结果和视野。实际改列时保留原通道的校准、拟合区间、模型和Ratio来源关系，仅为新增信号生成默认参数；更改时间解释后需重新确认基线。

- 0.5.8 最终便携版：159项自动测试与10项端到端检查通过；未改列映射时完整保留参数／缓存结果／通道和视野，实际改列时参数与Ratio关系保留。布局覆盖100%、125%、150%、175%。


未发布源码修改：31项预处理／Ratio／阶段／列映射相关测试通过；独立离屏Qt检查通过（差分控件按模式显示、按钮移除、隐藏权重不阻挡Ratio、新导入及弹窗的独立Ratio默认值、旧项目保留原选择）。未进行打包、发布、安装更新或缩放档位检查。

未发布源码针对性验证：复现结果类型控件被压为0像素宽；修复后其宽度为167像素，并验证荧光通道dF/F0、独立Ratio通道dR/R0显示正确；此前后台曲线加工结束后保留当前页（现已由加工后切换到多通道预览取代），完成提示为“曲线加工完成”。仅检查默认显示环境，未打包或检查缩放档位。

未发布多通道预览：全套167项自动测试通过，其中8项新增检查覆盖页签顺序、默认全选、按实际计算结果提供指标、显示勾选独立于处理设置、Qt原生勾选区拖放、真实鼠标拖动Y轴名称排序并保留视野、加工后切页及使用加工结果、项目恢复和多通道Cursor绑定统计边界。未打包、未发布、未进行缩放档位检查。

未发布工作流升级：176项自动测试通过；对真实47626行Fluorescence.csv完成后台算法与离屏Qt界面实测，原文件哈希不变。详见OPTIMIZATION_NOTES_20261107.md；未打包，未做缩放档位检查。


See [RELEASE_0.6.0.md](docs/releases/RELEASE_0.6.0.md) for research analysis validation and limits.

0.6.2 release validation (2026-11-07): 213 source tests passed. Final frozen executable passed --self-check, --workflow-check, --update-check and --pretreat-check in independent output/profile folders at the default display environment. Pretreatment check completed in 189.1 seconds. No additional DPI-scale sweep was performed. Real A78 pretreatment exports passed downstream trial/file alignment and interval-statistic checks in the build environment; animal N remained one. See [RELEASE_0.6.2.md](docs/releases/RELEASE_0.6.2.md) and STAGED_ALIGNED_ANALYSIS.md for features and statistical limits.

Staged taskbar-icon fix after 0.6.2: set the stable Windows AppUserModelID before QApplication construction, explicitly assign the main-window logo and provide 16–256 px variants. Native Windows diagnostic verified the process AppUserModelID and nonzero WM_GETICON large/small handles without showing a window. Eight related UI regression tests passed. The taskbar's rendered appearance is not yet visually verified; no new package/feed publication was made for this fix.

0.6.3 release validation (2026-11-07): 230 source tests passed. The final executable passed self, workflow, update and pretreatment checks, plus layout checks at 100%, 125%, 150% and 175%. An additional normalized-DPI run verified exact effective device pixel ratios 1.0, 1.25, 1.5 and 1.75. Bilingual source display checks passed 37 cases per scale and generated 136 screenshots. Native Windows executable-icon extraction confirmed a transparent icon (82.5% near-transparent pixels at 64 px). Files dropdowns in analysis and pretreatment synchronize both directions and retain independent file settings. See [RELEASE_0.6.3.md](docs/releases/RELEASE_0.6.3.md) and DISPLAY_FIXES_20261107.md. Installed-app handoff remains user-initiated through Restart Fiber Studio.

0.6.4: 242 source tests and frozen self/workflow/update/pretreatment plus exact-scale 100/125/150/175 checks passed. Includes independent project windows, multi-project restart restoration, kinetic bands, total AUC and native class icons.

