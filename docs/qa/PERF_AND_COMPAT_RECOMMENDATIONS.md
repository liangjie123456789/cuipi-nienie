# 脆皮捏捏 V11 兼容性与性能优化建议（给 Codex 整合参考）

本清单基于 V10 基线与本地离线 V11（`脆皮捏捏-食物拟真版-v11.html`）的静态审计与自动化实测结果整理，按优先级排序，不直接修改 `index.html`。

---

## 1. 微信 / iOS Safari 音效可靠性（P1 优先修复）

### 1.1 修复 `audioReady()` 并发双次 `unlockEl.play()` 竞态（解决 `QA-01`）
- **现状**：`lastUnlockAt` 在 `el.play().then(...)` 回调里才更新，导致单次交互的 `touchstart`/`click`/`down()` 在 `4–13ms` 内连续调用两次 `el.currentTime = 0; el.play()`，在 iOS WebKit 上容易自中断。
- **建议改动**：
  - 增加 `let unlockPending = false;`：调用 `el.play()` 前立即检查 `if (unlockPending) return`，并同步设 `unlockPending = true`，在 `.then` 更新 `lastUnlockAt = Date.now(); unlockPending = false;`，在 `.catch` 复位 `unlockPending = false;`。
  - 若 `ac && ac.state === 'running' && now - lastUnlockAt < 3500`，无需重复触发 `unlockEl.play()`。

### 1.2 消除 `ac.state !== 'running'` 时的孤儿 `rub` 泄漏与解锁爆播（解决 `QA-02` & `QA-03`）
- **现状**：`S4B` 实测证实在 `ac` 未解锁期间拖动 450ms 会堆积 15 次 `resume()`、解锁瞬间 4ms 内同时爆播 13 段音效（含 4 段 `gain=0` 的孤儿 `rub` 音源），且 `thump()` 被静默丢弃。
- **建议改动**：
  1. **`rubSound(s)` 开头加门控**：`if (!ac || ac.state !== 'running' || !enabled || !gesture || s.speed < .035 || rub < .01) { stopRub(); return; }` —— 彻底杜绝 0-gain 孤儿 `rub` 节点。
  2. **`play()` 挂起队列加过期时间与去重**：不要每次 `play()` 都独立调用 `ac.resume().then(...)`；改为全局维护最多 `2` 条待播记录（含入队时间戳 `queuedAt`），仅保留单个共享的 `resumePromise`，解锁时丢弃 `performance.now() - queuedAt > 180` 的陈旧音效，避免 `touchend` 瞬间爆音。
  3. **`thump()` 在新鲜窗口内随 `resume` 补播**：若 `ac.state !== 'running'`，可复用同一套短窗口（`<150ms`）补播机制，保证首次按压有低频闷响。
  4. **补齐后台恢复钩子**：在 `visibilitychange` 之外增加 `window.addEventListener('pageshow', ...)` 以及创建 `ac` 时绑定 `ac.addEventListener('statechange', ...)`；一旦检测到 `ac.state === 'interrupted'`，重置 `lastUnlockAt = 0; audioPrimed = false;`，确保用户下一次轻点 100% 重拉起。

---

## 2. 手机流畅度、冷启动与内存优化（P2 重点建议）

### 2.1 按需惰性解码 `#materials` 的 3 张 WebP（降低冷启动白屏与峰值内存 ~65%）
- **现状**：V11 启动时通过 `foodSkins.forEach(loadFood)` 同时解码全部 3 张 WebP（`1024×525` + `1024×512` + `896×896`），并发执行 3 次 `getImageData` + 3 次 `512×512` 模糊投影 + 3 次 GL 纹理上传，冷启动图形内存峰值约 `19 MB`。
- **建议改动**：
  - 启动时**只立即加载当前款式 `index = 0`（爆浆炸鸡腿）**，让首屏最快出图；
  - 其余 2 款在首帧渲染完成后通过 `requestIdleCallback` / `setTimeout(..., 400)` 错峰逐个预热，或在用户点击切换时按需触发；
  - 投影生成完成后可释放临时 `surface` 画布引用（置 `surface.width = surface.height = 0`），帮助 Safari/WKWebView 尽早回收临时像素缓冲；
  - `loadFood()` 前置校验失败（长度超限或正则不匹配）时应设置 `f.failed = true`，防止 `main()` 第 `3280` 行永远 `return` 卡死。

### 2.2 裁剪 V11 片元着色器中不再执行的 18 个程序化 `for` 循环（缩短 iOS Metal 着色器首帧编译时间）
- **现状**：V11 已为鸡腿/红薯/波奇饭换用 `foodAlbedo` 真实摄影贴图，但 `fs` 里仍保留了 V10 的 `pankoLayer` / `clusterBalls` / `sugar` 等 18 个 `for` 循环作为 `foodWidth <= 0` 时的回退分支。虽然贴图就绪后运行时不走这些分支，但移动端 ANGLE/Metal 首次 `compileShader` / `linkProgram` 仍需编译完整控制流图。
- **建议改动**：贴图加载失败的极端降级场景用极简颜色渐变即可，移除未使用的重型 3×3 Voronoi 循环，能明显减少手机首开编译卡顿并缩小脚本体积。

### 2.3 降低连续揉捏期的临时堆分配与掉帧子步放大（解决 `QA-V11-03`）
- **现状**：V11 在 3.5s 连续揉捏期间产生了 `+11.7MB ~ +18.1MB` 临时堆分配波动；同时 `moveFluid`（`passes = ceil(dt * 92)`）和 `stepMash`（`n = ceil(dt / 0.010)` 内含 $O(N^2)$ `separate()`）在手机掉帧（`dt = 0.052`）时会把每帧计算量放大到 5–6 倍。
- **建议改动**：
  1. **限制最大子步数**：`moveFluid` 限制 `passes <= 3`，`stepMash` 限制 `n <= 3`（单帧物理步长封顶），防止低端机掉帧后陷入“越卡越算越多”的死亡螺旋；
  2. **复用热路径临时数组**：`inject()` 中的 `area` 数组与对象改为预分配的模块级定长 `Int32Array` / `Float32Array` 缓冲，避免每个流心子步创建上百个 `{k, w}` 短生命周期对象；
  3. **移动端动态降分辨率保护**：如果连续 `20` 帧平均 `dt > 24ms`（<42 FPS），可自动把 `renderScale` 上限从 `390` 温和降至 `300`（仅减小 GL/2D 像素填充压力，视觉几乎无损）；
  4. **单文件传输体积提示**：V11 已达 `2.31 MB`（+947 KB），开启 GitHub Pages Gzip 后仍约 `2.0 MB`（WebP/base64 压缩率有限）。若后续再加新食物，建议把 3 张 WebP 质量/尺寸微调至 `768px` 长边（肉眼在手机 390px 宽屏上几乎无差别，可省约 40% 体积与显存）。

---

## 3. 跨端与旧版浏览器兼容性建议

### 3.1 替换 `CanvasRenderingContext2D.filter = 'blur(10px)'`（兼容 iOS Safari `< 17.2`，解决 `QA-V11-04`）
- **位置**：V11 第 `1403` 行（以及盘子/桌布投影处）。
- **建议**：在 `512×512` 投影画布改为先绘制到 `64×64` 离屏画布再放大绘回 `512×512`（利用 Canvas 双线性插值自然柔化），或使用 `ctx.shadowColor = '#481702'; ctx.shadowBlur = 16;`，全版本 iOS Safari 14+ 和微信内置浏览器均可稳定出柔光投影。

### 3.2 WebGL 降级、指针捕获与防误触小修（解决 `QA-V11-01`, `QA-V11-02`, `QA-05`, `QA-06`）
1. **`!useGL` 时隐藏 `#gl`**：初始化处改为 `if (!gl) $('gl').hidden = true;`，避免软件模式下残留一张 `1237×974` 空画布；同时在 `software()` 里对 `index < 3 && foodSkins[index]?.ready` 启用透明遮罩裁剪，避免鸡腿细骨下沿露出一丝底泥边。
2. **`setPointerCapture` 加保护**：第 `3236` 行改为 `try { toy.setPointerCapture(e.pointerId); } catch {}`，防止特定 Android/iOS WebView 或快速中断指针抛未捕获 `NotFoundError`。
3. **微信防下拉回弹兜底**：在 `#app` 上对非 `<dialog>` 区域注册 `{ passive: false }` 的 `touchmove` `preventDefault()`（当前仅靠 CSS `touch-action: none`），防止用户在顶部栏/底部空白桌布滑动时误拉出微信“此网页由…提供”黑底回弹层。
4. **键盘与无障碍细节**：`ArrowLeft`/`ArrowRight` 在焦点位于 `#prev`/`#next`/`#dots .dot` 时也允许切换；`#dots` 的 `role="tab"` 改用 `aria-selected` 同步选中态。

---

## 4. V11 合入仓库后的快速回归命令

```bash
# 1. 静态、44 段音效 SHA-256 与 WebP 材质自动验收
python3 tests/check_static_and_audio.py index.html \
  --baseline-samples-sha 73eb71a04f80bec3d214cc8eaad817c4a9a947e19c367a5b5631e585576c595d \
  --json-out docs/qa/results/v11_merged_static.json

# 2. 本地启动测试台，依次打开正常模式、WebGL 禁用模式与 390x844 模拟手机视口
python3 -m http.server 8767 --bind 127.0.0.1
# http://127.0.0.1:8767/tests/harness.html?target=../index.html&w=960&h=680
# http://127.0.0.1:8767/tests/harness.html?target=../index.html&w=960&h=680&nogl=1
# http://127.0.0.1:8767/tests/harness.html?target=../index.html&w=390&h=844
```
