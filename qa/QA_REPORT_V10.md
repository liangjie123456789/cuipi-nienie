# 脆皮捏捏 V10 QA 测试记录（基线报告）

- **被测对象**：`index.html`（基线分支 `gemini/v10`，commit `2462111`）
- **QA 分支**：`gemini/qa`（仅包含测试脚本与测试记录，未改动 `index.html`）
- **测试日期**：2026-12-30
- **测试脚本与原始证据**：
  - 静态 + 44 段音效校验脚本：`qa/check_static_and_audio.py`
  - 无侵入式浏览器探针测试页：`qa/harness.html`（同源 iframe 挂载 `../index.html`，零修改被测代码，后续 V11 可直接复跑）
  - 静态与音频原始输出：`qa/results/v10_static_audio.json`
  - 浏览器自动化指标原始输出：`qa/results/v10_browser_metrics.json`

---

## 1. 环境说明：实测 vs 模拟 vs 待真机验证

> **重要声明**：本次执行环境为 **macOS (Apple Silicon) 桌面工作站，未连接实体 iPhone 真机**。因此 **iPhone 真机 Safari 与微信内置浏览器均未进行真机实测**，仅完成了桌面 Chromium 实测与受限行为模拟。

| 测试维度 | 桌面 Chromium 实测 | 桌面模拟（非真机） | 待 iPhone 真机验证（Safari / 微信） |
| --- | :---: | :---: | :---: |
| 1. 7 款样式切换与残留清理 | ✅ 实测（1280×840） | ✅ 模拟手机视口（390×844 排版） | ⬜ 待真机触摸切换验证 |
| 2. 44 段音效数据与解码完整性 | ✅ 静态 PCM + 浏览器 WebAudio 双实测 | — | ⬜ 待真机外放听感抽检 |
| 3. 首按是否有声 | ✅ 桌面首次点击实测 | ⚠️ 仅模拟 `suspended` 延迟解锁路径 | ⬜ **高优先级**：iPhone 静音键开/关首按、微信 WKWebView 首按 |
| 4. 切后台再回来恢复声音 | — | ✅ 模拟 `visibilitychange` + 模拟 iOS 非手势 `resume()` 被拦截 | ⬜ **高优先级**：真机锁屏/切 App/接电话/微信浮窗返回 |
| 5. 连续揉捏是否卡顿 | ✅ 桌面 GPU（dpr=2）实测 | ✅ 模拟 390×844 视口（仍为桌面 GPU） | ⬜ **高优先级**：iPhone 真机持续揉捏 30s+ 帧率与发热降频 |

---

## 2. 总览结果（5 大检查项）

| 检查项 | 结论 | 核心数据 / 摘要 | 关联问题 |
| --- | :---: | --- | --- |
| **1. 7 款切换** | ⚠️ 基本通过（1 项轻度交互缺陷） | `#next`/`#prev`/7 个 `#dots` 全部正常切换，7 款 WebGL 画面独立清晰，捏碎中途切换无碎屑/流心残留，0 报错；但点击按钮后焦点停在 `<button>` 导致键盘方向键失效。 | `QA-05`, `QA-06` |
| **2. 44 段音效完整性** | ✅ 通过 | 9 类共 **44/44** 段 16-bit PCM（29400Hz）静态解码 + 浏览器 `OfflineAudioContext` 实解全部通过；总时长 `16.904s`，单段 `122.28ms–1054.01ms`，峰值 `0.6645–0.9276`，无静音/NaN/截断；SHA-256 `73eb71a04f80bec3...` 与 `main` 字节一致。 | 无 |
| **3. 首按是否有声** | ⚠️ 桌面通过 / iOS 存竞态风险 | 桌面首次按 `#toy` 4ms 内触发 2 段真实音效 + 1 次 `thump` 低频；但发现 **双次 `unlockEl.play()` 并发打断竞态**，且在 `ac.state !== 'running'` 异步恢复路径下会丢首按 `thump()`。 | `QA-01`, `QA-03` |
| **4. 切后台再回来恢复声音** | ❌ 模拟 iOS 受限场景检出明确缺陷 | 普通桌面 `visibilitychange` 正常 `running → suspended → running`（8ms 恢复），静音切后台不漏音；但模拟 **iOS 拦截非手势 `resume()` 且拖拽期间尚未 `touchend` 解锁** 时，一次 450ms 拖拽堆积 **14 次 `resume` 回调**，解锁瞬间 **4ms 内同时爆播 12 段音效**，其中含 **4 段 0-gain 孤儿 `rub` 音源泄漏**，且缺少 `pageshow`/`statechange` 兜底。 | `QA-01`, `QA-02`, `QA-03` |
| **5. 连续揉捏是否卡顿** | ✅ 桌面实测满帧 / ⚠️ 移动端存在 GPU 与 GC 风险 | 桌面 `960×680`（GL 缓冲 `1237×974`）及模拟手机 `390×844`（GL 缓冲 `890×701`）四款压测均稳定 **60.0–60.3 FPS**，`maxMs ≤ 17.7ms`，`>33ms` 卡顿帧 `0`；但 3.5s 揉捏产生 `+4.6MB ~ +6.9MB` 临时堆分配波动，且片元着色器含 18 个 `for` 循环（鸡腿/波奇饭单像素最高 27–45 次晶格查询），需在 iPhone 真机实测。 | `QA-04` |

---

## 3. 详细问题清单（附复现步骤与实测证据）

### `QA-01` [高 / P1] `audioReady()` 异步更新 `lastUnlockAt` 导致单次交互内并发两次 `unlockEl.play()`，在 iOS Safari/微信下可能自中断静音解锁
- **涉及模块**：音频解锁（`index.html` 第 `2605-2617` 行、第 `3106` 行）
- **现象**：`lastUnlockAt` 仅在 `el.play().then(...)` 异步回调中更新。用户单次点击/触摸触发 `window` 捕获阶段的 `touchstart`/`touchend`/`click` 与组件内 `down()` / `reset()` 的 `audioReady()` 时，两次调用间隔仅 `4–13ms`，都会命中 `now - lastUnlockAt > 3500`，导致第二次 `el.currentTime = 0; el.play()` 打断第一次尚未完成的 `play()`（在 iOS WebKit 上常见 `AbortError` 并可能影响 AVAudioSession 切换）。
- **复现步骤**：
  1. 打开 `qa/harness.html?w=960&h=680`，等待 `#status` 变为 `READY:`。
  2. 点击 iframe 内的 `#next` 按钮（或切后台返回后点击 `#toy`）。
  3. 点击 `#btn-probe` 查看 `mediaPlays`。
- **实测证据**（摘自 `qa/results/v10_browser_metrics.json`）：
  - `S3B_first_next`：单次点击 `#next` 触发 `mediaPlaysCount: 2`，时间戳分别为 `t=13915`（dt=19ms）与 `t=13928`（dt=6ms），间隔仅 **13ms**。
  - `S4A_post_return_tap`：切后台返回后单次点击 `#toy` 触发 `mediaPlaysCount: 2`，时间戳分别为 `t=26462`（dt=15ms）与 `t=26466`（dt=11ms），间隔仅 **4ms**。
- **给 Codex 的参考方向**：在发起 `el.play()` 前即同步置位 `unlockInFlight` 或乐观记录尝试时间戳（失败时在 `.catch()` 回退），避免同一次手势周期内重复重置 `el.currentTime = 0`。

---

### `QA-02` [高 / P1] `ac.state !== 'running'` 期间连续揉捏会导致音效积压并在解锁瞬间并发爆播，且 `rubSound()` 泄漏 0-gain 孤儿音源
- **涉及模块**：切后台恢复 / 首按异步恢复（`index.html` 第 `2659-2678` 行）
- **现象**：
  1. `play(tag, ...)` 在 `ac.state !== 'running'` 时无上限地将每次调用挂到 `ac.resume().then(() => startSample(...))` 上。在 iOS Safari / 微信切后台返回后，若 `visibilitychange` 内的非手势 `resume()` 被系统拦截，用户立刻按住拖拽揉捏直到松手（`touchend`）才真正解锁，拖拽期间积压的所有音效会在解锁瞬间 **同一毫秒并发爆播**。
  2. 更严重的是：`rubSound(s)`（第 `2673` 行）以 `gain = 0` 调用 `friction = play('rub', 0, ...)`，希望靠后续帧调节 `friction.vol.gain`；但在 `ac.state !== 'running'` 时 `play()` 返回 `null`，却仍把 `startSample('rub', 0, ...)` 挂进 `resume().then(...)`，导致 `friction` 始终为 `null`，每 `0.10s` 泄漏一个无法被 `stopRub()` 停止的 0-gain `AudioBufferSourceNode`。
- **复现步骤**（已通过 `qa/harness.html` 稳定复现）：
  1. 打开 `qa/harness.html?w=960&h=680`，先点击 `#toy` 使音频进入 `running`。
  2. 点击 `#btn-4b-start`（模拟切后台 `hidden=true` → 返回前台 `hidden=false` 时非手势 `resume()` 被 iOS 拒绝，并将后续 `resume()` 暂挂以模拟等待 `touchend`）。
  3. 在 iframe 内 `#toy` 上持续按住拖动约 `450ms` 并松手。
  4. 点击 `#btn-4b-unlock` 释放暂挂的 `resume()`，读取 `#qa-out`。
- **实测证据**（摘自 `qa/results/v10_browser_metrics.json` -> `s4b_simulated_ios_blocked_resume_and_drag`）：
  - 450ms 拖拽期间：`resumeCallsCount` 累积至 **15**（其中 14 次暂挂），拖拽中 `realSfxCount: 0`。
  - 解锁瞬间（`t = 30077..30081`，仅 **4ms 窗口**）：一次性同时启动 **12 个** `AudioBufferSourceNode`！
  - 其中 **4 个**为泄漏的 `gainAtStart: 0` 孤儿 `rub` 音源（时长分别达 `888ms`、`955ms`、`1054ms`、`980ms`）。
- **给 Codex 的参考方向**：
  - `rubSound()` 在 `ac.state !== 'running'` 时直接返回，不调用 `play('rub', 0, ...)`；
  - `play()` 挂起的待播队列应只保留最近 `1–2` 个新鲜事件（如延迟 `>180ms` 丢弃过期回调），防止解锁时旧音效爆棚。

---

### `QA-03` [中 / P2] `thump()` 在 `ac.state !== 'running'` 时直接静默丢弃，且切后台恢复缺少 `pageshow` / `statechange` 监听
- **涉及模块**：首按反馈与后台恢复（`index.html` 第 `2680-2689` 行、第 `3121` 行）
- **现象**：
  1. `thump(strength)` 第 `2681` 行判断 `if(!ac||!enabled||ac.state!=='running')return;`，若首次按压或切后台返回后首次按压时 `AudioContext` 尚未同步变为 `running`（iOS 常见），低频按压闷响会被彻底丢弃。
  2. 后台恢复仅监听了 `visibilitychange`（第 `3121` 行），未监听 `window` 的 `pageshow`（iOS Safari BFCache / 微信部分页面切回场景）以及 `ac.addEventListener('statechange', ...)`（捕获 iOS 来电/通知触发的 `interrupted` 状态）。
- **复现步骤**：
  1. 同 `QA-02` 的 `S4B` 流程（或运行 `python3 qa/check_static_and_audio.py` 查看 `static_risk_findings`）。
- **实测证据**：
  - `S4B_during_drag` 与 `S4B_after_unlock` 中整个拖拽击碎 13 片脆壳过程 `oscillatorThumpCount: 0`（正常 `S3A_tap1/tap2` 每次点击均产生 `1` 次 `sine` 振荡器）。
  - 静态扫描 `v10_static_audio.json` 确认 `pageshow_listener_lines: []`、`audio_statechange_listener_lines: []`。
- **给 Codex 的参考方向**：在 `thump()` 支持随一次短暂有效窗口内的 `resume()` 补播；在 `visibilitychange` 之外增加 `pageshow` 与 `ac.onstatechange` 监听，当遇到 `interrupted` 时重置 `audioPrimed = false` 与 `lastUnlockAt = 0` 以便下次手势可靠重拉起。

---

### `QA-04` [中 / P2 — 需真机确认] 连续揉捏桌面满帧，但存在高频临时内存分配与移动端 GPU 着色器负载风险
- **涉及模块**：渲染与物理主循环（`index.html` 片元着色器 18 个 `for` 循环、`animateFilling` / `stepMash` / `drawPieces`）
- **现象**：
  1. 在 Apple Silicon macOS 桌面 GPU 上，桌面（`960×680`，GL 缓冲 `1237×974`）与模拟手机视口（`390×844`，GL 缓冲 `890×701`）的 3.5s 连续揉捏均跑满 **60.0–60.3 FPS**，`maxMs ≤ 17.7ms`，`0` 帧超过 33ms。
  2. 但压测观测到 3.5s 揉捏内 JS 堆增长 **`+4,622 KB`（鸡腿手机视口）至 `+6,932 KB`（土豆手机视口）**（闲置后 GC 回收 `-5,809 KB` / `-8,452 KB`），说明每帧存在较多短生命周期对象分配（如 `inject()` 的临时 `area` 数组、`drawPieces()` 逐碎片创建渐变与闭包等）。
  3. 静态分析显示：`index.html` 片元着色器共含 **18 个 `for` 循环**（`drumstickShell` 单像素约 27 次 3×3 晶格计算、`pokeBowlShell` 局部重叠区最高 45 次、露出泥面 `embeddedFlakes` 再加 18 次）；且掉帧时 `moveFluid` 的 `passes = ceil(dt * 92)` 与 `stepMash` 的 `n = ceil(dt / 0.010)`（内部 `separate()` 为 $O(N^2)$）在 `dt = 0.052` 时会放大到 **5–6 倍子步**，在弱机/发热 iPhone 上存在正反馈掉帧风险。
  4. 注：本次 3.5s 压测停留在 Stage 1（剩余 81–96 片壳），全碎后的 Stage 2/3 还会叠加每帧一次 `256×256` 的 `mashTex` (`texSubImage2D`) 上传。
- **复现步骤**：
  1. 打开 `qa/harness.html?w=390&h=844`，点击 `#btn-perf` 并在 3.5s 内对鸡腿 / 波奇饭 / 土豆做连续双指挤压与快速画圈揉捏。
  2. 对比 `fps`、`p95Ms`、`maxMs`、`jankOver33ms`、`heapDeltaKB`。
- **实测证据**（摘自 `qa/results/v10_browser_metrics.json`）：

| 视口（模拟） | 款式 | GL 缓冲尺寸 | FPS | avg / p95 / max (ms) | >33ms 卡顿帧 | 堆内存变化 (KB) |
| --- | --- | --- | ---: | :---: | ---: | ---: |
| `960×680` (dpr=2) | 闲置基准 (2s) | `1237×974` | `60.3` | `16.58 / 17.7 / 17.7` | `0` | `-5809` |
| `960×680` (dpr=2) | 爆浆炸鸡腿 (3.5s) | `1237×974` | `60.1` | `16.63 / 17.2 / 17.7` | `0` | `+5199` |
| `960×680` (dpr=2) | 焦糖芝士红薯 (3.5s) | `1237×974` | `60.1` | `16.65 / 17.0 / 17.6` | `0` | `+526` |
| `960×680` (dpr=2) | 三文鱼波奇饭 (3.5s) | `1237×974` | `60.3` | `16.59 / 17.5 / 17.7` | `0` | `-860` |
| `960×680` (dpr=2) | 流心土豆 (3.5s) | `1237×974` | `60.2` | `16.61 / 16.9 / 17.6` | `0` | `-3055` |
| `390×844` (dpr=2 模拟) | 闲置基准 (2s) | `890×701` | `60.3` | `16.59 / 17.3 / 17.7` | `0` | `-8452` |
| `390×844` (dpr=2 模拟) | 爆浆炸鸡腿 (3.5s) | `890×701` | `60.0` | `16.66 / 17.4 / 17.6` | `0` | `+4622` |
| `390×844` (dpr=2 模拟) | 三文鱼波奇饭 (3.5s) | `890×701` | `60.1` | `16.65 / 16.9 / 17.4` | `0` | `+144` |
| `390×844` (dpr=2 模拟) | 流心土豆 (3.5s) | `890×701` | `60.1` | `16.63 / 17.1 / 17.7` | `0` | `+6932` |

- **给 Codex 的参考方向**：在 V11 整合流心/揉捏物理时，可考虑限制 `moveFluid` / `stepMash` 单帧最大子步上限（避免掉帧死循环）、复用临时数组降低 GC 抖动，并在真机实测若发现 `drumstick`/`pokebowl` 掉帧，再评估降低移动端 `renderScale` 上限或预烘焙静态壳纹理。

---

### `QA-05` [低 / P3] 点击顶部切换按钮或圆点后，键盘 `ArrowLeft` / `ArrowRight` 切换失效
- **涉及模块**：键盘切换交互（`index.html` 第 `3085-3093` 行）
- **现象**：用户鼠标点击 `#prev`、`#next` 或 `#dots .dot` 后，浏览器焦点停留在 `<button>` 上；此时按键盘左/右方向键，第 `3085` 行 `if(... || e.target.tagName==='BUTTON') return;` 直接拦截，导致方向键毫无反应，直到点击空白区域失焦后才恢复。
- **复现步骤**：
  1. 打开 `index.html`，点击顶部 `#dots` 任意圆点或 `#next`。
  2. 不点击空白处，直接按键盘 `ArrowRight`。
  3. 观察标题 `#name` 未变化；再点击背景空白处后按 `ArrowRight`，标题正常切换。
- **实测证据**：Suite 1 自动化复现确认（焦点在 `#dots .dot` / `#again` 时 `ArrowRight` 无变化；移焦到空白背景后 `焦糖芝士红薯 → 三文鱼波奇饭` 切换成功）。
- **给 Codex 的参考方向**：对于 `ArrowLeft`/`ArrowRight`（尤其当焦点在 `#prev`/`#next`/`#dots .dot` 上时）允许直接切换，或仅在 `Space`/`Enter` 键时跳过 `BUTTON` 避免重复触发按钮。

---

### `QA-06` [极低 / P4] `#dots` 无障碍属性混用 `role="tab"` 与 `aria-current="true"`
- **涉及模块**：款式切换栏语义（`index.html` 第 `91` 行、第 `2706-2709` 行）
- **现象**：`#dots` 容器声明了 `role="tablist"`、子按钮声明了 `role="tab"`，但选中态写入的是 `aria-current="true"` 而非 ARIA Tab 规范要求的 `aria-selected="true"`。不影响视觉与功能，仅影响读屏软件语义。

---

## 4. iPhone 真机（Safari + 微信内置浏览器）手动验收清单（待补测）

由于本环境无实体真机，以下 6 项需在 **iPhone 真机** 上分别用 **Safari** 与 **微信内打开链接** 各测 1 遍（V11 合并部署前或部署到预览链接后执行）：

1. **静音键开启（拨片红线）+ 首按**：全新冷启动打开页面，**第一下直接轻点食物中心**，确认是否立即响起脆皮咔嚓声（检查是否需第二下才出声）。
2. **首次直接长按拖拽（不松手）**：全新打开页面，第一指直接按住并拖动 1.5 秒不抬手，确认拖拽**过程中**就有声音，而不是抬手瞬间才“啪”地爆出一堆延迟声音（直接验证 `QA-02`）。
3. **微信浮窗 / 切去其他 App 15 秒再切回**：捏碎一部分脆壳后，切回手机桌面或打开其他 App 停留 15 秒再切回原页面，第一下轻点是否立刻恢复声音、是否存在多段音效同时爆播。
4. **锁屏唤醒 / 来电中断恢复**：游玩中锁屏 10 秒再解锁回页面，点击食物确认声音恢复。
5. **静音开关 + 切后台**：点右上角静音 → 切后台再回来（确认不自动发声）→ 再取消静音并捏食物（确认立刻有声）。
6. **真机连续揉捏 30 秒流畅度**：重点对 `爆浆炸鸡腿`、`三文鱼波奇饭` 捏碎全部脆皮进入全泥阶段并持续快速揉捏 30 秒，肉眼观察是否掉帧、跟手延迟或手机明显发烫（可打开 `qa/harness.html?w=360&h=640` 读取实时 FPS）。

---

## 5. V11 复测指南（待 Codex 推送 V11 后执行）

V11 到达仓库后，只需在 V11 所在分支或将 `qa/` 检出，执行：
```bash
# 1) 静态 + 44 段音效 SHA-256 与 PCM 完整性复测
python3 qa/check_static_and_audio.py index.html --json-out qa/results/v11_static_audio.json

# 2) 启动本地静态服务并用浏览器打开 qa/harness.html 复跑 S2~S5
python3 -m http.server 8766 --bind 127.0.0.1
# 访问 http://127.0.0.1:8766/qa/harness.html?w=960&h=680
# 与   http://127.0.0.1:8766/qa/harness.html?w=390&h=844
```
重点对比：
- `samples_sha256` 是否保持 `73eb71a04f80bec3...`（44/44 段无损）；
- `QA-01`（双次 `mediaPlays`）、`QA-02`（`S4B` 0-gain 孤儿 `rub` 与爆播）、`QA-03`（`thump` 与 `pageshow`/`statechange`）、`QA-05`（按钮聚焦后方向键）是否已关闭；
- V11 新流心物理与揉捏手感在 `960×680` 与 `390×844` 下的 `fps` / `p95Ms` / `maxMs` / `heapDeltaKB` 对比本基线是否回归。
