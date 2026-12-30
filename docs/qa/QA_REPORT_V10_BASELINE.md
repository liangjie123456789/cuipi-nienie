# 脆皮捏捏 V10 基线 QA 测试记录

- **测试版本**：`gemini/v10`（commit `2462111`，仓库根目录 `index.html`）
- **QA 分支**：`gemini/qa`（仅在 `tests/` 和 `docs/qa/` 新增脚本与记录，未改动 `index.html`）
- **测试日期**：2026-12-30
- **测试脚本与原始数据**：
  - `tests/check_static_and_audio.py`
  - `tests/harness.html` / `tests/browser_qa_runner.js`
  - `docs/qa/results/v10_static_audio.json`
  - `docs/qa/results/v10_browser_metrics.json`

---

## 1. 测试设备与边界声明（实测 vs 模拟 vs 未测）

> **未测真机声明**：本环境为 macOS（Apple Silicon）桌面工作站，**未连接实体手机**。以下真机环境均标明 **未测**：
> - iPhone 真机微信内置浏览器：**未测**
> - iPhone 真机 Safari：**未测**
> - Android 真机微信内置浏览器：**未测**

| 检查项 | 桌面 Chromium 实测 | 桌面模拟（非真机） | 真机状态 |
| --- | :---: | :---: | :---: |
| 7 款食物切换 & 中途切换清理 | ✅ 1280×840 实测 | ✅ 390×844 手机视口模拟 | ⬜ 未测 |
| 44 段音效完整性（9 组 44 段） | ✅ 静态 PCM + 浏览器 WebAudio 双实测 | — | ⬜ 未测 |
| 首按是否有声 | ✅ 桌面首次点击实测 | ⚠️ 模拟延迟解锁路径 | ⬜ 未测 |
| 切后台再回来恢复声音 | — | ✅ 模拟 `visibilitychange` + 模拟 iOS 非手势 `resume()` 被拦截 | ⬜ 未测 |
| 连续揉捏流畅度与卡顿 | ✅ 桌面 GPU（dpr=2）实测 | ✅ 模拟 390×844 视口（桌面 GPU） | ⬜ 未测 |

---

## 2. V10 基线核心数据

1. **44 段音效完整性（PASS）**：
   - 9 组数量精确：`tap:3, tick:4, snap:5, tear:5, bit:6, fold:5, snow:8, rub:4, crush:4`（合计 44 段）。
   - SHA-256：`73eb71a04f80bec3d214cc8eaad817c4a9a947e19c367a5b5631e585576c595d`（与 `main` 字节完全一致）。
   - 总时长 `16.904s`，单段 `122.28ms–1054.01ms`，峰值 `0.6645–0.9276`，0 NaN / 0 静音 / 0 解码异常。
2. **7 款切换（PASS，1 条轻度键盘缺陷 `QA-05`）**：
   - `#next` 完整循环 7 次、`#prev` 回绕（`0→6`）、7 个 `#dots` 直接点选全部通过，7 款 WebGL 渲染画面独立清晰，0 报错。
   - 捏碎 `爆浆炸鸡腿` 至剩 106 片后切到 `焦糖芝士红薯`，碎屑/流心/提示文案完全清空。
3. **首按声音与切后台恢复（桌面 PASS / 模拟 iOS 检出 `QA-01`, `QA-02`, `QA-03`）**：
   - 桌面首次点击 `#toy`：`4ms` 内触发 2 段真实音效 + 1 次 `thump`，`AudioContext` 惰性创建成功（交互前 `contextsCount = 0`）。
   - 桌面普通 `visibilitychange`：`running → suspended → running`（`8ms` 恢复），静音切后台不漏音（`realSfxCount = 0`），取消静音后立即恢复发声。
   - **模拟 iOS 阻塞非手势 `resume()` 场景（`S4B`）**：450ms 拖拽堆积 14 次 `resume` 回调，解锁瞬间 `4ms` 内并发爆播 12 段音效，含 **4 段 `gain=0` 孤儿 `rub` 音源泄漏**，且全部 `thump()` 被静默丢弃。
4. **连续揉捏性能基线（桌面 GPU 实测满帧）**：
   - 桌面 `960×680`（GL `1237×974`）：闲置 `60.3 FPS`；鸡腿/红薯/波奇饭/土豆 3.5s 连续揉捏均为 **`60.1–60.3 FPS`**，`maxMs ≤ 17.7ms`，`>33ms` 卡顿帧 `0`，堆波动 `+0.5MB ~ +5.2MB`。
   - 模拟手机 `390×844`（GL `890×701`）：闲置 `60.3 FPS`；鸡腿/波奇饭/土豆 3.5s 连续揉捏均为 **`60.0–60.1 FPS`**，`maxMs ≤ 17.7ms`，`>33ms` 卡顿帧 `0`，堆波动 `+0.1MB ~ +6.9MB`。

---

## 3. V10 基线检出问题索引（详见 `QA_REPORT_V11.md` 复测状态）

- **`QA-01` [P1]**：`audioReady()` 异步更新 `lastUnlockAt` 导致单次交互在 `4–13ms` 内并发两次 `unlockEl.play()`（`S3B_first_next`、`S4A_post_return_tap` 复现，100% 必现）。
- **`QA-02` [P1]**：`ac.state !== 'running'` 期间拖拽堆积 `resume().then` 回调并在解锁瞬间并发爆播，同时 `rubSound()` 每 0.1s 泄漏一个 `gain=0` 的孤儿 `rub` 音源（`S4B` 100% 必现）。
- **`QA-03` [P2]**：`thump()` 在 `ac.state !== 'running'` 时直接丢弃；缺少 `pageshow` 与 `AudioContext.statechange`（`interrupted`）恢复钩子。
- **`QA-04` [P2]**：高频临时堆分配与 18 个 GLSL 循环 + 动态子步在弱机/发热 iPhone 上存在掉帧风险（需真机实测）。
- **`QA-05` [P3]**：点击 `#prev`/`#next`/`#dots` 后焦点停留在 `<button>`，导致键盘 `ArrowLeft`/`ArrowRight` 被 `e.target.tagName === 'BUTTON'` 拦截（100% 必现）。
- **`QA-06` [P4]**：`#dots` 声明了 `role="tab"` 但使用 `aria-current="true"` 而非 `aria-selected="true"`。
