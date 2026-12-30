# 脆皮捏捏 V11（本地离线版）QA 复测报告

- **测试版本**：本地离线文件 `脆皮捏捏-食物拟真版-v11.html`（`2.31 MB`，2,420,385 字节；基于 `gemini/v10` `2462111`）
  > 注：线上 GitHub Pages 链接仍为旧版，不代表 V11；本次测试严格只读测试本地 V11 副本，未修改仓库 `index.html`。
- **对比基线**：`docs/qa/QA_REPORT_V10_BASELINE.md`（V10）
- **原始证据**：
  - 静态 + 44 段音效 + WebP 材质校验：`docs/qa/results/v11_static_audio.json`
  - 浏览器自动化指标：`docs/qa/results/v11_browser_metrics.json`

---

## 1. 测试环境声明（实测 vs 模拟 vs 未测）

- **已实测环境**：macOS（Apple Silicon）+ 内置桌面 Chromium WebView（dpr=2，桌面 GPU）。
- **模拟项（单独列明，不等同真机结果）**：
  - `390×844` 手机排版、页面误滚动检查与连续揉捏帧率（桌面 GPU 模拟视口）
  - `visibilitychange` 切后台返回 & 模拟 iOS 非手势 `resume()` 被拦截场景（`S4A`/`S4B`）
  - `nogl=1` 禁用 WebGL 的软件 2D 降级模式
  - 合成双指 `PointerEvent` 同时按压 + 先松第一根手指（`S6`）
- **未测项（无实体真机）**：
  - ❌ **iPhone 真机微信内置浏览器**：未测
  - ❌ **iPhone 真机 Safari**：未测
  - ❌ **Android 真机微信内置浏览器**：未测

---

## 2. Codex 协作说明「V11 六大复测重点」逐项验收

| # | 场景 | 预期 | V11 实测结果 | 证据摘要 |
| :-: | --- | --- | :---: | --- |
| 1 | **鸡腿、红薯的边角** | 肉厚处和两头能捏，旁边的空盘不响应 | ✅ **通过** | 鸡腿空盘点击 3 处（左上/右上/右下）均保持完整未裂；左厚肉与右细骨端点击均正常裂开（剩 133 片），未触碰中间保持完整。红薯空盘点击 2 处无响应；左右尖头均正常裂开（剩 132 片）。 |
| 2 | **三文鱼波奇饭** | 配料有清晰纹理，破口附近露出米白软馅 | ✅ **通过** | `896×896` 透明 WebP 纹理清晰（三文鱼丁、牛油果、毛豆、黄瓜、紫甘蓝、米粒分明），破口处露出哑光米白软馅与流心（剩 123 片）。 |
| 3 | **三个新款和土豆** | 左右各按一处，各自从当地裂口出馅，未触碰的中间不自动开口 | ✅ **通过** | 在鸡腿、红薯、波奇饭、土豆上做左右双指同时捏 + 先松第一根手指继续拖动第二根，4 款均仅在左右触点各自裂开出馅，**未触碰的中间完全无自动开口**，先松第一根手指后第二根手指继续跟手揉捏（另记录 `QA-V11-02` 捕获异常兜底建议）。 |
| 4 | **有脆皮时拖动** | 裂口处的软馅受压、跟手移动，松手回弹，盘里的流心保留 | ✅ **通过** | 鸡腿/红薯/波奇饭/土豆在 Stage 1 连续拖拽揉捏时，软馅随手指凹陷与位移、松手回弹、溢出至盘面的流心持续保留。 |
| 5 | **WebGL 不可用** | 切换和按压都能操作，未破裂区域仍显示完整表皮 | ⚠️ **基本通过（2 项轻度瑕疵）** | `nogl=1` 禁用 WebGL 后 0 JS 报错，完整 WebP 表皮清晰显示，可正常切换和按压破裂（鸡腿 119 片、波奇饭 124 片）；但发现鸡腿裂开时细骨下沿有轻微米白底泥露边，且 `gl === null` 时 `#gl` 未隐藏（详见 `QA-V11-01`）。 |
| 6 | **全碎后/连续重置** | 可继续揉捏；重置后清空碎片、流心和上次按压状态 | ✅ **通过** | 15 次 25ms 间隔连续快速重置+切换耗时 `603ms`，0 新增报错，碎屑/流心/按压状态清空彻底，`scrollY === 0` 无页面误滚动。 |

---

## 3. 核心基线项对比（V10 vs V11）

| 检查维度 | V10 基线 | V11 本地离线版 | 变化评估 |
| --- | --- | --- | --- |
| **44 段音效字节一致性** | 44/44（`73eb71a0...`） | 44/44（`73eb71a0...`，`baseline_match=True`） | ✅ 完全一致无损 |
| **文件体积** | `1.40 MB`（1,472,862 B） | `2.31 MB`（2,420,385 B，含 3 张 WebP `701 KB`） | ⚠️ 增大 +64%，微信冷加载略慢 |
| **首按响应延迟（Input→Paint）** | — | 首按 `29.1ms`，后续 `10.7–15.7ms`（均值 `16.0ms`） | ✅ 1 帧级响应 |
| **连续揉捏 FPS（桌面 960×680）** | `60.1–60.3 FPS`（0 卡顿帧） | `60.1–60.2 FPS`（`maxMs ≤ 17.7ms`，0 卡顿帧） | ✅ 持平满帧 |
| **连续揉捏 FPS（模拟 390×844）** | `60.0–60.1 FPS`（0 卡顿帧） | `60.1–60.2 FPS`（`maxMs ≤ 17.6ms`，0 卡顿帧） | ✅ 持平满帧（真机待测） |
| **3.5s 揉捏临时堆波动（heapDelta）** | `+0.1MB ~ +6.9MB` | `+11.7MB ~ +18.1MB`（鸡腿桌面 `+18,073 KB`） | ⚠️ 临时对象分配显著上升（见 `QA-V11-03`） |
| **V10 音频缺陷 `QA-01 / 02 / 03`** | 存在 | **依然存在**（`S4B` 仍复现 13 段爆播 + 4 段 0-gain 泄漏） | ❌ 需在 V11 整合前修复 |

---

## 4. V11 逐条问题记录（按严重度排序）

### `QA-01` [P1 / 高] 继承自 V10：`audioReady()` 异步更新 `lastUnlockAt` 导致单次交互并发两次 `unlockEl.play()`
- **版本与设备**：V10 & V11 / 桌面 Chromium（实测）+ iOS Safari/微信（高风险）
- **复现频率**：100%（单次点击切换按钮或后台返回首按必现）
- **最短复现步骤**：
  1. 用 `tests/harness.html?target=/v11_readonly.html` 打开页面；
  2. 点击 `#next`（或模拟切后台返回后点击 `#toy`）；
  3. 点 `#btn-probe` 查看 `mediaPlays`。
- **期望**：单次手势最多发起一次静音 WAV `el.play()`。
- **实际表现**：`4–13ms` 内连续调用两次 `el.currentTime = 0; el.play()`（`index.html` / `v11` 第 `2780-2787` 行），在 iOS WebKit 易造成前一次 `play()` 抛 `AbortError` 中断 AVAudioSession 切换。
- **修复建议**：见 `docs/qa/PERF_AND_COMPAT_RECOMMENDATIONS.md` §1.1。

---

### `QA-02` [P1 / 高] 继承自 V10：`ac.state !== 'running'` 期间拖动堆积并发爆播，且 `rubSound()` 泄漏 0-gain 孤儿音源
- **版本与设备**：V10 & V11 / 桌面 Chromium 模拟 iOS 受限恢复（`S4B`）
- **复现频率**：100%（只要 `AudioContext` 尚未 `running` 时发生拖拽揉捏必现）
- **最短复现步骤**：
  1. 打开 `tests/harness.html?target=/v11_readonly.html`，先点一次 `#toy`；
  2. 点 `#btn-4b-start`（模拟切后台返回时非手势 `resume()` 被 iOS 拒绝并等待 `touchend`）；
  3. 在 `#toy` 上持续拖拽约 `450ms` 并松手，再点 `#btn-4b-unlock`。
- **期望**：未解锁时不泄漏音源；解锁后仅播放当前新鲜交互声音，不把 0.5 秒前的旧音效一次性炸出。
- **实际表现（V11 实测证据）**：`V11_S4B_unlock` 显示 `releasedPendingResumes: 15`，解锁瞬间同时触发 **`13` 段音效**，其中 **`4` 段为 `gainAtStart: 0` 的孤儿 `rub` 音源**，且 `oscillatorThumpCount: 0`（全部低频闷响丢失）。代码位置：V11 第 `2838-2860` 行。
- **修复建议**：见 `docs/qa/PERF_AND_COMPAT_RECOMMENDATIONS.md` §1.2。

---

### `QA-03` [P2 / 中] 继承自 V10：`thump()` 在异步恢复期丢音 + 缺少 `pageshow` / `AudioContext.statechange` 后台恢复监听
- **版本与设备**：V10 & V11 / 静态扫描 + `S4B` 模拟
- **复现频率**：100%（静态缺失；`S4B` 必现 `oscillatorThumpCount: 0`）
- **最短复现步骤**：运行 `python3 tests/check_static_and_audio.py <v11.html>` 或执行 `S4B`。
- **代码位置**：V11 第 `2861` 行（`thump`）、第 `3289` 行（仅监听 `visibilitychange`）。
- **影响**：iOS Safari BFCache / 微信浮窗返回 / 来电中断进入 `interrupted` 状态后可能恢复不稳定，且首按缺少低频扎实感。

---

### `QA-V11-04` [P2 / 中] V11 新增兼容性：`loadFood()` 使用 `mask.filter = 'blur(10px)'` 在 iOS Safari `< 17.2` 失效
- **版本与设备**：V11 新增（V10 背景/盘子已存在类似用法，V11 扩展到 3 款主食物投影）/ 静态兼容性审计
- **代码位置**：V11 第 `1403` 行：`mask.filter='blur(10px)';skinQuad(mask,f);`
- **影响**：iOS Safari `< 17.2` 及对应旧版 iOS 微信 WKWebView 不支持 `CanvasRenderingContext2D.filter`，会直接忽略模糊，导致鸡腿、红薯、波奇饭底部投影变成生硬的深棕色锐利剪影。
- **修复建议**：改用全版本兼容的 `ctx.shadowColor` + `ctx.shadowBlur` 或小尺寸离屏画布（`64×64`→`512×512`）双线性降采样模糊。

---

### `QA-V11-03` [P2 / 中] V11 性能与内存：冷启动同时解码 3 张大图（约 19MB 峰值显存/内存）+ 揉捏期 `+18MB` 临时堆波动
- **版本与设备**：V11 / 桌面 Chromium 实测（`v11_static_audio.json` & `v11_browser_metrics.json`）
- **证据**：
  1. 3 张 WebP（`1024×525`, `1024×512`, `896×896`，合计 `701 KB`）在启动时由 `foodSkins.forEach(loadFood)`（第 `3290` 行）一次性并发解码并生成 RGBA ImageData（`7.11 MB`）+ `cover` 掩码 + 3 张 `512×512` 投影画布 + 3 张 GL 纹理，峰值图形内存约 `19 MB`。
  2. 3.5s 连续揉捏期间 `heapDeltaKB` 最高达 **`+18,073 KB`**（鸡腿桌面）与 **`+13,983 KB`**（鸡腿手机视口），虽随后会被 GC 回收，但在内存紧张的 iOS 微信 WKWebView 中易引发 GC 卡顿尖峰。
  3. 片元着色器仍保留 **18 个** V10 遗留程序化 `for` 循环（V11 贴图就绪后实际不走这些分支，但冷启动编译着色器仍需编译它们）。
- **修复建议**：详见 `docs/qa/PERF_AND_COMPAT_RECOMMENDATIONS.md` §2。

---

### `QA-V11-02` [P2 / 中] `toy.setPointerCapture(e.pointerId)` 未做 `try/catch` 保护
- **版本与设备**：V10 & V11 / `tests/harness.html` `S6` 与 `S5-Latency` 实测复现
- **复现频率**：合成/已结束指针 100% 抛未捕获异常
- **代码位置**：V11 第 `3236` 行：`toy.setPointerCapture(e.pointerId);`
- **影响**：一旦在移动端 WebView / 快捷取消手势 / 自动化测试中遇到指针已失效，抛出 `NotFoundError` 会中断 `pointerdown` 后续逻辑（包括第 `3237` 行 `mirrorOwner` 赋值）。建议包一层 `try { toy.setPointerCapture(e.pointerId); } catch {}`。

---

### `QA-V11-01` [P3 / 低] WebGL 不可用（2D 软件降级）时鸡腿细骨下沿轻微露泥边 + `#gl` 未隐藏
- **版本与设备**：V11 / `tests/harness.html?target=/v11_readonly.html&nogl=1` 实测
- **复现频率**：100%（禁用 WebGL 并捏开鸡腿必现）
- **最短复现步骤**：
  1. 打开 `tests/harness.html?target=/v11_readonly.html&w=960&h=680&nogl=1`；
  2. 点击鸡腿中部并拖动捏开约 15 片脆皮；
  3. 观察鸡腿右半侧细骨下边缘及 `#qa-out` 中的 `ui.glHidden`。
- **实际表现**：
  1. 2D 降级整体可玩且 0 报错，但鸡腿破开后底层 2D 泥轮廓（第 `2533` 行 `radius = .904`）在细骨凹颈下方比透明 WebP 略宽几像素，露出一小条米白边。
  2. 第 `1338` 行 `if(gl)try{...}catch{useGL=false;$('gl').hidden=true}` 仅在 `catch` 内隐藏 `#gl`，当 `getContext('webgl')` 直接返回 `null` 时 `#gl` 仍保持 `hidden = false` 并维持 `1237×974` 画布尺寸。

---

### `QA-05` & `QA-06` [P3–P4 / 低] 继承自 V10：按钮聚焦后键盘方向键失效 & `#dots` ARIA 属性混用
- **位置**：V11 第 `3255` 行（`e.target.tagName==='BUTTON'` 拦截 `ArrowLeft`/`ArrowRight`）、第 `2890` 行（`role="tab"` 搭配 `aria-current` 而非 `aria-selected`）。

---

## 5. 待补测真机清单（供后续真机验收填写）

| 测试设备 / 系统 / 浏览器 | 静音键首按 | 首指长按 1.5s 拖拽 | 切后台/微信浮窗 15s 返回 | 锁屏/来电恢复 | 鸡腿+波奇饭连续揉捏 30s 流畅度 | 页面误滚动 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| iPhone / iOS __ / 微信 __ | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 |
| iPhone / iOS __ / Safari __ | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 |
| Android / __ / 微信 __ | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 | ⬜ 未测 |
