// 液态玻璃按钮引擎（三层：Background → Glass → Content）
// - Background：页面 5 段 RGB 渐变 + 面板合成，渲染到离屏 paintComposeRT 并生成 mipmap
// - Glass：每个按钮由共享 WebGL2 上下文绘制到离屏 FBO 视口，再拷到按钮内部的 2D canvas
//   （按钮 DOM 仍是唯一命中区，文字/图标作为 Content 层保持在最上方，不参与折射与模糊）
// - 无 WebGL2 / 初始化失败时不加 html.lg-on，页面回退到原有 CSS 玻璃样式
import { FULLSCREEN_VS, BACKGROUND_FS, PANEL_FS, GLASS_FS } from './shaders'

const HOST_SELECTOR = [
  '.el-button',
  '.el-radio-button',
  '.settings-tab',
  '.sample-card',
  '.evidence-toggle',
  '.ev-more',
  '.s-del',
].join(', ')

const PANEL_SELECTOR = [
  '.sidebar',
  '.panel',
  '.hero',
  '.chat-top',
  '.composer',
  '.bubble-assistant',
  '.stat-card',
  '.settings-tabs',
  '.evidence-card',
  '.el-message-box',
  '.el-dialog',
].join(', ')

// 材质参数（按 24 条规范设定）
const M = {
  pad: 14, // CSS px：四周留白，容纳外阴影与 Outer 溢出采样
  ior: 1.46,
  dispersion: 0.045,
  normalTransition: 0.16, // p 空间（按钮高度 = 1）
  thickness: 0.075,
  backgroundDistance: 0.2,
  roughness: 0.32,
  rimDisp: 5, // CSS px
  lodFace: 2.2,
  lodInner: 0.5,
  lodOuter: 3.2,
  shadow: 0.3,
  specGain: 1.35,
  envGain: 1.1,
  milky: 0.07,
}

const FALLBACK_TINT = { a: [255 / 255, 252 / 255, 240 / 255], b: [236 / 255, 238 / 255, 214 / 255], alpha: 0.55 }

let started = false

export function initLiquidGlass() {
  if (started) return
  started = true
  try {
    start()
  } catch (err) {
    started = false
    // 初始化失败：保持原有 CSS 玻璃样式，不影响功能
    console.warn('[liquid-glass] WebGL 初始化失败，回退 CSS 玻璃：', err && err.message ? err.message : err)
  }
}

function start() {
  const glCanvas = document.createElement('canvas')
  glCanvas.width = 8
  glCanvas.height = 8
  const gl = glCanvas.getContext('webgl2', {
    alpha: true,
    premultipliedAlpha: true,
    antialias: false,
    depth: false,
    stencil: false,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  })
  if (!gl) throw new Error('WebGL2 unavailable')

  // ---------- 着色器程序 ----------
  const compile = (type, src) => {
    const sh = gl.createShader(type)
    gl.shaderSource(sh, src)
    gl.compileShader(sh)
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      const log = gl.getShaderInfoLog(sh)
      gl.deleteShader(sh)
      throw new Error('shader compile: ' + log)
    }
    return sh
  }
  const link = (fsSrc) => {
    const vs = compile(gl.VERTEX_SHADER, FULLSCREEN_VS)
    const fs = compile(gl.FRAGMENT_SHADER, fsSrc)
    const prog = gl.createProgram()
    gl.attachShader(prog, vs)
    gl.attachShader(prog, fs)
    gl.linkProgram(prog)
    gl.deleteShader(vs)
    gl.deleteShader(fs)
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      const log = gl.getProgramInfoLog(prog)
      throw new Error('program link: ' + log)
    }
    return prog
  }
  const uniformsOf = (prog, names) => {
    const out = {}
    for (const n of names) out[n] = gl.getUniformLocation(prog, n)
    return out
  }

  const bgProg = link(BACKGROUND_FS)
  const bgU = uniformsOf(bgProg, ['uSize', 'uDim', 'uDimColor'])
  const panelProg = link(PANEL_FS)
  const panelU = uniformsOf(panelProg, ['uRect', 'uRadius', 'uAlpha', 'uColor'])
  const glassProg = link(GLASS_FS)
  const glassU = uniformsOf(glassProg, [
    'uBackdrop',
    'uViewport',
    'uCellCss',
    'uCellDev',
    'uBtnCss',
    'uRectPos',
    'uPadCss',
    'uRadiusCss',
    'uTintA',
    'uTintB',
    'uTintAlpha',
    'uTime',
    'uHover',
    'uPress',
    'uFocus',
    'uDisabled',
    'uIor',
    'uDispersion',
    'uNormalTransition',
    'uGlassThickness',
    'uBackgroundDistance',
    'uRoughness',
    'uRimDisp',
    'uLodFace',
    'uLodInner',
    'uLodOuter',
    'uShadowStrength',
    'uSpecGain',
    'uEnvGain',
    'uMilky',
  ])

  // 绑定静态纹理单元
  gl.useProgram(glassProg)
  gl.uniform1i(glassU.uBackdrop, 0)

  // ---------- paintComposeRT（背景层，带 mipmap 的离屏纹理） ----------
  const rt = { tex: null, fbo: null, w: 0, h: 0 }
  function ensureRT(w, h) {
    if (rt.w === w && rt.h === h && rt.tex) return
    if (rt.tex) gl.deleteTexture(rt.tex)
    if (rt.fbo) gl.deleteFramebuffer(rt.fbo)
    rt.w = w
    rt.h = h
    rt.tex = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D, rt.tex)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null)
    rt.fbo = gl.createFramebuffer()
    gl.bindFramebuffer(gl.FRAMEBUFFER, rt.fbo)
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, rt.tex, 0)
    gl.bindFramebuffer(gl.FRAMEBUFFER, null)
  }

  // ---------- 主题令牌 / 面板材质（缓存，避免每帧读计算样式） ----------
  const palette = { glassRgb: [1, 1, 1], k: 1, dim: 0 }
  function readPalette() {
    const cs = getComputedStyle(document.documentElement)
    palette.dim = document.documentElement.dataset.theme === 'dark' ? 0.7 : 0
    const rgbRaw = (cs.getPropertyValue('--glass-rgb') || '').trim()
    const rgb = parseRgbString(rgbRaw)
    if (rgb) palette.glassRgb = rgb
    const k = parseFloat(cs.getPropertyValue('--glass-k'))
    palette.k = Number.isFinite(k) ? k : 1
  }

  function parseRgbString(raw) {
    if (!raw) return null
    const nums = raw
      .replace(/[,\/]/g, ' ')
      .split(/\s+/)
      .map((s) => parseFloat(s))
      .filter((n) => Number.isFinite(n))
    if (nums.length < 3) return null
    return [nums[0] / 255, nums[1] / 255, nums[2] / 255]
  }
  function readRgb(cs, name, fallback) {
    const rgb = parseRgbString((cs.getPropertyValue(name) || '').trim())
    return rgb || fallback
  }
  function readAlpha(cs, name, fallback) {
    const n = parseFloat(cs.getPropertyValue(name))
    return Number.isFinite(n) ? n : fallback
  }

  // ---------- 宿主（按钮）注册表 ----------
  const hosts = new Map()
  // ---------- 面板注册表 ----------
  const panels = new Map()
  const dirtyEls = new Set()
  let pendingScan = false
  let bgDirty = true
  let dirty = true

  function addHost(el) {
    if (hosts.has(el) || !el.isConnected) return
    const canvas = document.createElement('canvas')
    canvas.className = 'lg-surface'
    canvas.setAttribute('aria-hidden', 'true')
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const st = {
      el,
      canvas,
      ctx,
      info: null,
      isRadio: el.matches('.el-radio-button'),
      cssKey: '',
      w: 0,
      h: 0,
    }
    // 用 data-* 标记宿主：Vue 重渲染时会整体覆写 class，data 属性不会被抹掉
    el.setAttribute('data-lg-host', '1')
    el.appendChild(canvas)
    hosts.set(el, st)
    refreshHostStyle(st)
    dirty = true
  }

  function refreshHostStyle(st) {
    const el = st.el
    const cs = getComputedStyle(el)
    let radiusRaw = parseFloat(cs.borderTopLeftRadius) || 0
    if (st.isRadio) {
      const inner = el.querySelector('.el-radio-button__inner')
      if (inner) radiusRaw = parseFloat(getComputedStyle(inner).borderTopLeftRadius) || radiusRaw
    } else if (radiusRaw >= 900) {
      // 999px 胶囊在渲染时按按钮高度取一半即可，保留原值
    }
    const bl = parseFloat(cs.borderLeftWidth) || 0
    const bt = parseFloat(cs.borderTopWidth) || 0
    const a = readRgb(cs, '--lg-tint-a', FALLBACK_TINT.a)
    const b = readRgb(cs, '--lg-tint-b', FALLBACK_TINT.b)
    const alpha = readAlpha(cs, '--lg-tint-alpha', FALLBACK_TINT.alpha)
    let act = null
    if ((cs.getPropertyValue('--lg-active-tint-a') || '').trim() || (cs.getPropertyValue('--lg-active-tint-alpha') || '').trim()) {
      act = {
        a: readRgb(cs, '--lg-active-tint-a', a),
        b: readRgb(cs, '--lg-active-tint-b', b),
        alpha: readAlpha(cs, '--lg-active-tint-alpha', alpha),
      }
    }
    st.info = { radiusRaw, bl, bt, a, b, alpha, act }
  }

  function addPanel(el) {
    if (panels.has(el) || !el.isConnected) return
    panels.set(el, { a: 0.55, b: 0.42, radiusRaw: 24, sig: '', rect: null, w: 0, h: 0 })
    refreshPanelStyle(el)
    bgDirty = true
  }

  function refreshPanelStyle(el) {
    const ps = panels.get(el)
    if (!ps) return
    const cs = getComputedStyle(el)
    ps.a = readAlpha(cs, '--lg-panel-a', 0.55)
    ps.b = readAlpha(cs, '--lg-panel-b', 0.42)
    const rad = parseFloat(cs.borderTopLeftRadius)
    ps.radiusRaw = Number.isFinite(rad) ? rad : 24
    ps.sig = '' // 强制下一帧重新检测
    bgDirty = true
  }

  // ---------- DOM 扫描 ----------
  function scanTree(root) {
    if (!root) return
    if (root.nodeType === 9) root = root.body
    if (!root || root.nodeType !== 1) return
    if (root.matches) {
      if (root.matches(HOST_SELECTOR)) addHost(root)
      if (root.matches(PANEL_SELECTOR)) addPanel(root)
    }
    if (root.querySelectorAll) {
      const hs = root.querySelectorAll(HOST_SELECTOR)
      for (let i = 0; i < hs.length; i++) addHost(hs[i])
      const ps = root.querySelectorAll(PANEL_SELECTOR)
      for (let i = 0; i < ps.length; i++) addPanel(ps[i])
    }
  }

  const observer = new MutationObserver((muts) => {
    for (const m of muts) {
      if (m.type === 'childList') {
        if (m.removedNodes && m.removedNodes.length) dirty = true
        for (const n of m.addedNodes) {
          if (n.nodeType === 1) {
            if (n.classList && n.classList.contains('lg-surface')) continue
            scanTree(n)
          }
        }
        if (m.addedNodes.length || m.removedNodes.length) pendingScan = true
      } else if (m.type === 'attributes') {
        if (m.target && m.target.nodeType === 1) {
          if (m.target.classList && m.target.classList.contains('lg-surface')) continue
          dirtyEls.add(m.target)
        }
      }
    }
  })
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['class'],
  })

  function processStyleDirty() {
    if (!dirtyEls.size) return
    let changed = false
    for (const el of dirtyEls) {
      if (!el.isConnected) continue
      const st = hosts.get(el)
      if (st) {
        refreshHostStyle(st)
        changed = true
      }
      if (panels.has(el)) {
        refreshPanelStyle(el)
        changed = true
      }
    }
    dirtyEls.clear()
    if (changed) {
      bgDirty = true
      dirty = true
    }
  }

  function refreshAll() {
    readPalette()
    for (const st of hosts.values()) refreshHostStyle(st)
    for (const el of panels.keys()) refreshPanelStyle(el)
    bgDirty = true
    dirty = true
  }
  readPalette()
  scanTree(document.body)
  window.addEventListener('jzw-theme-change', refreshAll)
  document.documentElement.classList.add('lg-on')

  // ---------- 交互 / 视口变化：让降级为静态渲染（减少动态效果）时也能及时刷新 ----------
  const markDirty = () => {
    dirty = true
  }
  window.addEventListener('resize', () => {
    bgDirty = true
    dirty = true
  })
  window.addEventListener('scroll', markDirty, { capture: true, passive: true })
  for (const ev of ['pointerover', 'pointerout', 'pointerdown', 'pointerup', 'pointercancel', 'focusin', 'focusout', 'change']) {
    document.addEventListener(ev, markDirty, true)
  }

  // ---------- 面板矩形跟踪（检测滚动/布局变化 → 重绘 paintComposeRT） ----------
  function trackPanels() {
    for (const [el, ps] of panels) {
      if (!el.isConnected) {
        panels.delete(el)
        bgDirty = true
        continue
      }
      const r = el.getBoundingClientRect()
      if (r.width < 1 || r.height < 1) {
        if (ps.sig !== 'hidden') {
          ps.sig = 'hidden'
          ps.rect = null
          bgDirty = true
        }
        continue
      }
      const sig = `${Math.round(r.left * 2)},${Math.round(r.top * 2)},${Math.round(r.right * 2)},${Math.round(r.bottom * 2)}`
      if (sig !== ps.sig) {
        ps.sig = sig
        ps.rect = { left: r.left, top: r.top, right: r.right, bottom: r.bottom }
        bgDirty = true
      }
    }
  }

  // ---------- 背景层绘制 ----------
  function paintBackground() {
    const vw = Math.max(1, Math.round(window.innerWidth))
    const vh = Math.max(1, Math.round(window.innerHeight))
    if (rt.w !== vw || rt.h !== vh) ensureRT(vw, vh)

    gl.bindFramebuffer(gl.FRAMEBUFFER, rt.fbo)
    gl.viewport(0, 0, rt.w, rt.h)
    gl.disable(gl.BLEND)
    gl.disable(gl.SCISSOR_TEST)
    gl.useProgram(bgProg)
    gl.uniform2f(bgU.uSize, rt.w, rt.h)
    gl.uniform1f(bgU.uDim, palette.dim)
    gl.uniform3f(bgU.uDimColor, 3 / 255, 14 / 255, 8 / 255)
    gl.drawArrays(gl.TRIANGLES, 0, 3)

    // 合成按钮背后的毛玻璃面板（按 DOM 顺序 ≈ 绘制顺序）
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    gl.enable(gl.SCISSOR_TEST)
    gl.useProgram(panelProg)
    const col = palette.glassRgb
    for (const [el, ps] of panels) {
      if (!ps.rect || !el.isConnected) continue
      const r = ps.rect
      const x0 = Math.floor(r.left)
      const x1 = Math.ceil(r.right)
      const yTop = Math.floor(r.top)
      const yBot = Math.ceil(r.bottom)
      if (x1 - x0 < 1 || yBot - yTop < 1) continue
      // RT 坐标（原点左下）
      const ry0 = rt.h - yBot
      const ry1 = rt.h - yTop
      const sx0 = Math.max(0, x0)
      const sy0 = Math.max(0, ry0)
      const sx1 = Math.min(rt.w, x1)
      const sy1 = Math.min(rt.h, ry1)
      if (sx1 - sx0 < 1 || sy1 - sy0 < 1) continue
      gl.scissor(sx0, sy0, sx1 - sx0, sy1 - sy0)
      gl.viewport(sx0, sy0, sx1 - sx0, sy1 - sy0)
      gl.uniform4f(panelU.uRect, x0, ry0, x1, ry1)
      let rad = ps.radiusRaw
      if (!(rad >= 0)) rad = 24
      gl.uniform1f(panelU.uRadius, Math.max(0, rad))
      const aTop = Math.min(1, Math.max(0, ps.a * palette.k))
      const aBot = Math.min(1, Math.max(0, ps.b * palette.k))
      gl.uniform2f(panelU.uAlpha, aBot, aTop)
      gl.uniform3f(panelU.uColor, col[0], col[1], col[2])
      gl.drawArrays(gl.TRIANGLES, 0, 3)
    }
    gl.disable(gl.SCISSOR_TEST)
    gl.disable(gl.BLEND)
    gl.bindFramebuffer(gl.FRAMEBUFFER, null)

    // 生成 mipmap，供片元着色器 textureLod 采样模糊层级
    gl.activeTexture(gl.TEXTURE0)
    gl.bindTexture(gl.TEXTURE_2D, rt.tex)
    gl.generateMipmap(gl.TEXTURE_2D)
  }

  // ---------- 玻璃层渲染 ----------
  function isActive(st) {
    const el = st.el
    if (el.classList.contains('active') || el.classList.contains('is-active')) return true
    if (st.isRadio) {
      const input = el.querySelector('input')
      return !!(input && input.checked)
    }
    return false
  }

  function renderHosts(vw, vh, timeSec) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const items = []
    let maxW = 0
    let maxH = 0
    for (const [el, st] of hosts) {
      if (!el.isConnected) {
        hosts.delete(el)
        continue
      }
      if (!st.info) continue
      if (st.canvas.parentNode !== el) el.appendChild(st.canvas)
      const r = el.getBoundingClientRect()
      if (r.width < 0.5 || r.height < 0.5) continue
      if (r.right < -M.pad || r.left > vw + M.pad || r.bottom < -M.pad || r.top > vh + M.pad) continue
      const cellW = r.width + 2 * M.pad
      const cellH = r.height + 2 * M.pad
      const cw = Math.max(1, Math.round(cellW * dpr))
      const ch = Math.max(1, Math.round(cellH * dpr))
      if (cw > 2400 || ch > 2400) continue
      items.push({ el, st, r, cellW, cellH, cw, ch })
      if (cw > maxW) maxW = cw
      if (ch > maxH) maxH = ch
    }
    if (!items.length) return

    if (glCanvas.width < maxW || glCanvas.height < maxH) {
      glCanvas.width = Math.max(glCanvas.width, maxW)
      glCanvas.height = Math.max(glCanvas.height, maxH)
    }

    gl.bindFramebuffer(gl.FRAMEBUFFER, null)
    gl.disable(gl.BLEND)
    gl.disable(gl.SCISSOR_TEST)
    gl.useProgram(glassProg)
    gl.activeTexture(gl.TEXTURE0)
    gl.bindTexture(gl.TEXTURE_2D, rt.tex)
    gl.uniform2f(glassU.uViewport, vw, vh)
    gl.uniform1f(glassU.uPadCss, M.pad)
    gl.uniform1f(glassU.uIor, M.ior)
    gl.uniform1f(glassU.uDispersion, M.dispersion)
    gl.uniform1f(glassU.uNormalTransition, M.normalTransition)
    gl.uniform1f(glassU.uGlassThickness, M.thickness)
    gl.uniform1f(glassU.uBackgroundDistance, M.backgroundDistance)
    gl.uniform1f(glassU.uRoughness, M.roughness)
    gl.uniform1f(glassU.uRimDisp, M.rimDisp)
    gl.uniform1f(glassU.uLodFace, M.lodFace)
    gl.uniform1f(glassU.uLodInner, M.lodInner)
    gl.uniform1f(glassU.uLodOuter, M.lodOuter)
    gl.uniform1f(glassU.uShadowStrength, M.shadow)
    gl.uniform1f(glassU.uSpecGain, M.specGain)
    gl.uniform1f(glassU.uEnvGain, M.envGain)
    gl.uniform1f(glassU.uMilky, M.milky)
    gl.uniform1f(glassU.uTime, timeSec)

    for (const it of items) {
      const { el, st, r, cellW, cellH, cw, ch } = it
      const info = st.info
      const tint = isActive(st) && info.act ? info.act : info

      // 同步按钮内部 2D canvas 尺寸与偏移（cover 按钮 border-box + pad）
      const cssKey = `${cw}x${ch}|${cellW.toFixed(2)}x${cellH.toFixed(2)}|${info.bl}|${info.bt}`
      if (cssKey !== st.cssKey) {
        st.cssKey = cssKey
        if (st.canvas.width !== cw) st.canvas.width = cw
        if (st.canvas.height !== ch) st.canvas.height = ch
        const s = st.canvas.style
        s.left = `${-(M.pad + info.bl)}px`
        s.top = `${-(M.pad + info.bt)}px`
        s.width = `${cellW}px`
        s.height = `${cellH}px`
      }

      const hover = el.matches(':hover') ? 1 : 0
      const press = el.matches(':active') ? 1 : 0
      const focus =
        el.matches(':focus-visible') || (st.isRadio && el.querySelector('input:focus-visible')) ? 1 : 0
      const disabled =
        el.disabled || el.classList.contains('is-disabled') || el.getAttribute('aria-disabled') === 'true' ? 1 : 0

      let radius = info.radiusRaw
      if (!(radius >= 0)) radius = 0
      if (radius > r.width * 0.5) radius = r.width * 0.5
      if (radius > r.height * 0.5) radius = r.height * 0.5

      gl.viewport(0, 0, cw, ch)
      gl.uniform2f(glassU.uCellCss, cellW, cellH)
      gl.uniform2f(glassU.uCellDev, cw, ch)
      gl.uniform2f(glassU.uBtnCss, r.width, r.height)
      gl.uniform2f(glassU.uRectPos, r.left, r.top)
      gl.uniform1f(glassU.uRadiusCss, Math.max(0, radius))
      gl.uniform3f(glassU.uTintA, tint.a[0], tint.a[1], tint.a[2])
      gl.uniform3f(glassU.uTintB, tint.b[0], tint.b[1], tint.b[2])
      gl.uniform1f(glassU.uTintAlpha, tint.alpha)
      gl.uniform1f(glassU.uHover, hover)
      gl.uniform1f(glassU.uPress, press)
      gl.uniform1f(glassU.uFocus, focus)
      gl.uniform1f(glassU.uDisabled, disabled)
      gl.drawArrays(gl.TRIANGLES, 0, 3)

      const ctx = st.ctx
      ctx.clearRect(0, 0, cw, ch)
      ctx.drawImage(glCanvas, 0, glCanvas.height - ch, cw, ch, 0, 0, cw, ch)
    }
  }

  // ---------- 主循环 ----------
  const reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null
  const FRAME_MS = 1000 / 30
  let lastFrame = 0
  let timeSec = 0
  let rafId = 0

  function renderFrame(vw, vh, t) {
    if (pendingScan) {
      pendingScan = false
      scanTree(document.body)
    }
    processStyleDirty()
    trackPanels()
    if (bgDirty) {
      paintBackground()
      bgDirty = false
    }
    renderHosts(vw, vh, t)
  }

  function loop(ts) {
    rafId = requestAnimationFrame(loop)
    if (document.hidden) {
      lastFrame = ts
      return
    }
    const continuous = !(reduceMotion && reduceMotion.matches)
    if (!continuous && !dirty) return
    if (ts - lastFrame < FRAME_MS - 1) return
    const dt = Math.min(Math.max(ts - lastFrame, 0) / 1000, 0.1)
    lastFrame = ts
    if (continuous) timeSec += dt
    dirty = false

    const vw = window.innerWidth
    const vh = window.innerHeight
    if (vw !== lastVw || vh !== lastVh) {
      lastVw = vw
      lastVh = vh
      bgDirty = true
    }
    try {
      renderFrame(vw, vh, reduceMotion && reduceMotion.matches ? 0 : timeSec)
    } catch (err) {
      // 任何渲染错误都不应打断界面；回退 CSS 玻璃
      console.warn('[liquid-glass] 渲染中断，回退 CSS 玻璃：', err && err.message ? err.message : err)
      cancelAnimationFrame(rafId)
      observer.disconnect()
      document.documentElement.classList.remove('lg-on')
      for (const st of hosts.values()) {
        try {
          st.el.removeAttribute('data-lg-host')
          st.canvas.remove()
        } catch {
          /* ignore */
        }
      }
      hosts.clear()
      started = false
    }
  }
  let lastVw = window.innerWidth
  let lastVh = window.innerHeight
  rafId = requestAnimationFrame(loop)

  // 调试 / 验收钩子（不参与业务逻辑）
  window.__liquidGlass = {
    enabled: true,
    get hosts() {
      return hosts.size
    },
    get panels() {
      return panels.size
    },
    get time() {
      return timeSec
    },
  }
}
