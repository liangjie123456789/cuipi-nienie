/**
 * Browser-side non-invasive QA instrumentation & automated checks for 脆皮捏捏.
 *
 * Designed to be injected BEFORE page scripts (initHook) or run in DevTools / Playwright
 * without modifying index.html. Reusable on V10, V11, and future releases.
 */

// 1. Pre-load Audio/Event Hook (run via page.addInitScript or before first gesture)
window.__installQAAudioProbe = function installQAAudioProbe() {
  if (window.__qaProbe) return window.__qaProbe;
  const probe = {
    installedAt: performance.now(),
    contexts: [],
    resumeCalls: [],
    suspendCalls: [],
    bufferStarts: [],
    oscillatorStarts: [],
    mediaPlays: [],
    audioSessionWrites: [],
    errors: [],
    unhandledRejections: [],
  };

  window.addEventListener('error', (e) => {
    probe.errors.push({ msg: e.message, line: e.lineno, col: e.colno, t: performance.now() });
  });
  window.addEventListener('unhandledrejection', (e) => {
    probe.unhandledRejections.push({ reason: String(e.reason), t: performance.now() });
  });

  // Hook HTMLMediaElement.play (silent WAV unlock element)
  const origMediaPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function (...args) {
    const rec = {
      t: performance.now(),
      srcPrefix: (this.src || '').slice(0, 32),
      volume: this.volume,
      playsInline: this.playsInline,
      outcome: 'pending',
    };
    probe.mediaPlays.push(rec);
    const p = origMediaPlay.apply(this, args);
    if (p && typeof p.then === 'function') {
      p.then(
        () => { rec.outcome = 'resolved'; rec.resolvedAt = performance.now(); },
        (err) => { rec.outcome = 'rejected:' + (err && err.name || String(err)); rec.resolvedAt = performance.now(); }
      );
    } else {
      rec.outcome = 'sync';
    }
    return p;
  };

  // Hook WebAudio AudioContext
  const NativeAC = window.AudioContext || window.webkitAudioContext;
  if (NativeAC) {
    const WrappedAC = function (...args) {
      const ctx = new NativeAC(...args);
      const ctxInfo = {
        createdAt: performance.now(),
        initialState: ctx.state,
        sampleRate: ctx.sampleRate,
        stateHistory: [{ state: ctx.state, t: performance.now() }],
        ctx,
      };
      ctx.addEventListener('statechange', () => {
        ctxInfo.stateHistory.push({ state: ctx.state, t: performance.now() });
      });

      const origResume = ctx.resume.bind(ctx);
      ctx.resume = function () {
        const rec = { t: performance.now(), stateBefore: ctx.state, outcome: 'pending' };
        probe.resumeCalls.push(rec);
        return origResume().then(
          (v) => { rec.outcome = 'resolved'; rec.stateAfter = ctx.state; rec.resolvedAt = performance.now(); return v; },
          (err) => { rec.outcome = 'rejected:' + String(err); rec.stateAfter = ctx.state; throw err; }
        );
      };

      const origSuspend = ctx.suspend.bind(ctx);
      ctx.suspend = function () {
        const rec = { t: performance.now(), stateBefore: ctx.state, outcome: 'pending' };
        probe.suspendCalls.push(rec);
        return origSuspend().then(
          (v) => { rec.outcome = 'resolved'; rec.stateAfter = ctx.state; rec.resolvedAt = performance.now(); return v; },
          (err) => { rec.outcome = 'rejected:' + String(err); rec.stateAfter = ctx.state; throw err; }
        );
      };

      const origCreateBS = ctx.createBufferSource.bind(ctx);
      ctx.createBufferSource = function () {
        const node = origCreateBS();
        const origStart = node.start.bind(node);
        node.start = function (...sArgs) {
          const buf = node.buffer;
          let peak = 0;
          if (buf && buf.length > 0) {
            const ch = buf.getChannelData(0);
            const step = Math.max(1, Math.floor(ch.length / 256));
            for (let i = 0; i < ch.length; i += step) {
              const a = Math.abs(ch[i]);
              if (a > peak) peak = a;
            }
          }
          probe.bufferStarts.push({
            t: performance.now(),
            ctxState: ctx.state,
            bufferLength: buf ? buf.length : 0,
            sampleRate: buf ? buf.sampleRate : 0,
            durationMs: buf ? Math.round((buf.length / buf.sampleRate) * 1000) : 0,
            peak: Number(peak.toFixed(4)),
            playbackRate: node.playbackRate ? Number(node.playbackRate.value.toFixed(3)) : 1,
            startArg0: sArgs[0] ?? null,
          });
          return origStart(...sArgs);
        };
        return node;
      };

      const origCreateOsc = ctx.createOscillator.bind(ctx);
      ctx.createOscillator = function () {
        const osc = origCreateOsc();
        const origStart = osc.start.bind(osc);
        osc.start = function (...sArgs) {
          probe.oscillatorStarts.push({ t: performance.now(), ctxState: ctx.state, type: osc.type });
          return origStart(...sArgs);
        };
        return osc;
      };

      probe.contexts.push(ctxInfo);
      return ctx;
    };
    WrappedAC.prototype = NativeAC.prototype;
    window.AudioContext = WrappedAC;
    if (window.webkitAudioContext) window.webkitAudioContext = WrappedAC;
  }

  window.__qaProbe = probe;
  return probe;
};

// 2. Frame-time sampler for continuous kneading stress tests
window.__measureFrames = function measureFrames(durationMs) {
  return new Promise((resolve) => {
    const deltas = [];
    let last = performance.now();
    const start = last;
    const memStart = performance.memory ? performance.memory.usedJSHeapSize : null;
    function tick(now) {
      const dt = now - last;
      if (deltas.length > 0 || dt > 0) deltas.push(dt);
      last = now;
      if (now - start < durationMs) {
        requestAnimationFrame(tick);
      } else {
        const sorted = deltas.slice().sort((a, b) => a - b);
        const avg = deltas.reduce((s, x) => s + x, 0) / Math.max(1, deltas.length);
        const pct = (p) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] || 0;
        const memEnd = performance.memory ? performance.memory.usedJSHeapSize : null;
        resolve({
          frames: deltas.length,
          elapsedMs: Math.round(now - start),
          fps: Number((1000 / Math.max(0.1, avg)).toFixed(1)),
          avgMs: Number(avg.toFixed(2)),
          p50Ms: Number(pct(0.5).toFixed(2)),
          p95Ms: Number(pct(0.95).toFixed(2)),
          p99Ms: Number(pct(0.99).toFixed(2)),
          maxMs: Number((sorted[sorted.length - 1] || 0).toFixed(2)),
          jankOver33ms: deltas.filter((d) => d > 33.4).length,
          jankOver50ms: deltas.filter((d) => d > 50.0).length,
          heapDeltaKB: memStart != null && memEnd != null ? Math.round((memEnd - memStart) / 1024) : null,
        });
      }
    }
    requestAnimationFrame(tick);
  });
};
