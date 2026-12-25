// 液态玻璃（Liquid Glass）GLSL 着色器 —— WebGL2 / GLSL ES 3.00
// 结构：Background（paintComposeRT，可 mipmap / textureLod 采样）→ Glass（SDF 高度场 +
// 双界面折射 + Face/Inner/Outer 三路采样 + 色散 + GGX BRDF）→ Content（DOM 文字/图标，不参与折射）。
// 三个程序共用同一个全屏三角形顶点着色器（通过 gl_VertexID 生成，无顶点缓冲）。

export const FULLSCREEN_VS = `#version 300 es
precision highp float;
out vec2 vUV;
void main() {
  vec2 pos = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUV = pos;
  gl_Position = vec4(pos * 2.0 - 1.0, 0.0, 1.0);
}
`

// 背景层：把页面背景（5 段 RGB 渐变 + 极轻微颗粒/起伏，供折射采样有内容）渲染到 paintComposeRT。
// CSS：linear-gradient(135deg, rgb(4,37,9) 0%, rgb(9,66,23) 25%, rgb(22,95,57) 50%,
//                    rgb(81,143,92) 75%, rgb(188,213,172) 100%)
export const BACKGROUND_FS = `#version 300 es
precision highp float;
in vec2 vUV;
uniform vec2 uSize;
uniform float uDim;        // 深色主题夜色遮罩强度（浅色为 0）
uniform vec3 uDimColor;
out vec4 outColor;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

vec3 stopColor(float t) {
  vec3 c0 = vec3(4.0, 37.0, 9.0) / 255.0;
  vec3 c1 = vec3(9.0, 66.0, 23.0) / 255.0;
  vec3 c2 = vec3(22.0, 95.0, 57.0) / 255.0;
  vec3 c3 = vec3(81.0, 143.0, 92.0) / 255.0;
  vec3 c4 = vec3(188.0, 213.0, 172.0) / 255.0;
  if (t < 0.25) return mix(c0, c1, t / 0.25);
  if (t < 0.5) return mix(c1, c2, (t - 0.25) / 0.25);
  if (t < 0.75) return mix(c2, c3, (t - 0.5) / 0.25);
  return mix(c3, c4, (t - 0.75) / 0.25);
}

void main() {
  vec2 px = vUV * uSize;
  float yTop = uSize.y - px.y;
  // 135deg 渐变在矩形上的投影：t = (x + yTop) / (W + H)
  float t = clamp((px.x + yTop) / (uSize.x + uSize.y), 0.0, 1.0);
  vec3 col = stopColor(t);
  // 深色主题：与 .liquid-bg 的夜色遮罩保持一致
  col = mix(col, uDimColor, uDim);
  // 非常轻微的有机起伏（肉眼仍只看到 5 段渐变，但玻璃倒角处能采到细微明暗变化）
  float wave = sin(px.x * 0.009 + sin(px.y * 0.011) * 1.7) * sin(px.y * 0.008 + px.x * 0.003);
  col += wave * 0.008;
  // 与 .glass-noise 同量级的细颗粒
  col += (hash21(floor(px)) - 0.5) * 0.016;
  outColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`

// 面板层：把按钮背后的毛玻璃面板（侧栏、卡片、气泡、输入区等）以圆角半透明矩形合成进
// paintComposeRT，让玻璃按钮采样到与屏幕一致的背景色调（不使用 DOM 截图）。
export const PANEL_FS = `#version 300 es
precision highp float;
uniform vec4 uRect;    // x0, y0, x1, y1（RT 像素，原点左下）
uniform float uRadius; // 像素
uniform vec2 uAlpha;   // bottom, top
uniform vec3 uColor;
out vec4 outColor;

float sdRoundRect(vec2 p, vec2 hs, float r) {
  r = min(r, min(hs.x, hs.y));
  vec2 q = abs(p) - hs + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}

void main() {
  vec2 hs = 0.5 * (uRect.zw - uRect.xy);
  vec2 c = 0.5 * (uRect.zw + uRect.xy);
  vec2 p = gl_FragCoord.xy - c;
  float sdf = sdRoundRect(p, hs, uRadius);
  float aa = max(fwidth(sdf), 1e-4);
  float mask = 1.0 - smoothstep(-aa, aa, sdf);
  float vy = clamp((gl_FragCoord.y - uRect.y) / max(uRect.w - uRect.y, 1.0), 0.0, 1.0);
  float a = mix(uAlpha.x, uAlpha.y, vy) * mask;
  outColor = vec4(uColor * a, a);
}
`

// 玻璃层：读取 paintComposeRT，SDF 高度场 → 法线 → 双界面折射 → Face/Inner/Outer 三路采样 →
// 染色 → GGX + Smith height-correlated visibility + Schlick Fresnel → 外阴影。
export const GLASS_FS = `#version 300 es
precision highp float;

uniform sampler2D uBackdrop;   // paintComposeRT（带 mipmap）
uniform vec2 uViewport;        // CSS px
uniform vec2 uCellCss;         // GL cell 尺寸（按钮 + 2*pad），CSS px
uniform vec2 uCellDev;         // GL cell 尺寸，设备 px
uniform vec2 uBtnCss;          // 按钮 border-box 尺寸，CSS px
uniform vec2 uRectPos;         // 按钮左上角在视口中的位置，CSS px
uniform float uPadCss;         // 四周留白（阴影 / Outer 溢出）
uniform float uRadiusCss;      // 圆角半径，CSS px

uniform vec3 uTintA;           // 染色：左上
uniform vec3 uTintB;           // 染色：右下
uniform float uTintAlpha;
uniform float uTime;           // 秒
uniform float uHover;
uniform float uPress;
uniform float uFocus;
uniform float uDisabled;

uniform float uIor;            // 1.46
uniform float uDispersion;     // IOR ± dispersion（R/B 光路）
uniform float uNormalTransition; // 倒角过渡宽度（p 空间，按钮高度 = 1）
uniform float uGlassThickness;   // 玻璃厚度（p 空间）
uniform float uBackgroundDistance; // 背景平面距离（p 空间）
uniform float uRoughness;      // 感知粗糙度 0.32
uniform float uRimDisp;        // Inner / Outer 径向偏移（CSS px）
uniform float uLodFace;
uniform float uLodInner;
uniform float uLodOuter;
uniform float uShadowStrength;
uniform float uSpecGain;
uniform float uEnvGain;
uniform float uMilky;

out vec4 outColor;

float quintic(float t) { return t * t * t * (t * (t * 6.0 - 15.0) + 10.0); }

float sdRoundRect(vec2 p, vec2 hs, float r) {
  r = min(r, min(hs.x, hs.y));
  vec2 q = abs(p) - hs + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}

float interiorAt(vec2 q, vec2 hs, float r) {
  return max(-sdRoundRect(q, hs, r), 0.0);
}

vec2 clampUV(vec2 uv) { return clamp(uv, vec2(0.001), vec2(0.999)); }

// 双界面折射：入射（0,0,-1）→ refract(1/IOR) → 光程推进到背面 → refract(IOR) 出射 →
// 与 z = -uBackgroundDistance 背景平面求交 → 转回背景采样 UV。
// 偏移完全来自高度场、厚度与真实光程，不使用 normal.xy * strength。
vec2 traceUV(vec2 p, vec3 N, float height, float ior, vec2 baseUV) {
  vec3 I = vec3(0.0, 0.0, -1.0);
  vec3 R1 = refract(I, N, 1.0 / ior);
  if (dot(R1, R1) < 1e-6) R1 = I; // 全反射 / 零向量回退
  R1 = normalize(R1);
  float path = height / max(-R1.z, 0.025);
  vec3 backP = vec3(p, height) + R1 * path;
  vec3 R2 = refract(R1, vec3(0.0, 0.0, 1.0), ior);
  if (dot(R2, R2) < 1e-6) R2 = R1;
  R2 = normalize(R2);
  if (R2.z > -1e-4) R2 = R1; // 背面全反射：沿内射线继续，保持稳定
  float tHit = (-uBackgroundDistance - backP.z) / min(R2.z, -1e-4);
  vec2 hit = backP.xy + R2.xy * tHit;
  // p 空间（x 以高度为单位、y 向上）→ 背景 UV（y 向上）
  return baseUV + (hit - p) * (uBtnCss.y / uViewport);
}

void main() {
  vec2 cellCss = gl_FragCoord.xy * uCellCss / uCellDev; // 单元内坐标（y 向上，左下原点）
  vec2 localCss = vec2(cellCss.x - uPadCss, (uCellCss.y - cellCss.y) - uPadCss); // 按钮局部（左上原点）
  float btnH = max(uBtnCss.y, 1.0);
  float btnW = max(uBtnCss.x, 1.0);
  vec2 pCss = localCss - 0.5 * uBtnCss; // y 向下
  // 宽高比校正坐标：p = (UV - 0.5) * vec2(aspect, 1)；y 取向上
  vec2 p = vec2(pCss.x, -pCss.y) / btnH;
  vec2 hs = vec2(0.5 * btnW / btnH, 0.5);
  float rP = uRadiusCss / btnH;

  // ---- 二、SDF 轮廓：无噪声 surface SDF + fwidth 抗锯齿 Mask ----
  float glassSurfaceSdf = sdRoundRect(p, hs, rP);
  float aa = max(fwidth(glassSurfaceSdf), 1e-5);
  float mask = 1.0 - smoothstep(-aa, aa, glassSurfaceSdf);

  // ---- 三、高度场：quintic 倒角，t=1 后常量（中心完全平面）----
  float bevel = max(uNormalTransition * 0.82, 1e-4);
  float interior = max(-glassSurfaceSdf, 0.0);
  float tH = clamp(interior / bevel, 0.0, 1.0);
  float height = uGlassThickness * quintic(tH);

  // 法线：小核上下左右采样高度（核步长按规范 clamp(uNormalTransition*0.13, 0.003, 0.012)）
  float nStep = clamp(uNormalTransition * 0.13, 0.003, 0.012);
  float hL = uGlassThickness * quintic(clamp(interiorAt(p - vec2(nStep, 0.0), hs, rP) / bevel, 0.0, 1.0));
  float hR = uGlassThickness * quintic(clamp(interiorAt(p + vec2(nStep, 0.0), hs, rP) / bevel, 0.0, 1.0));
  float hD = uGlassThickness * quintic(clamp(interiorAt(p - vec2(0.0, nStep), hs, rP) / bevel, 0.0, 1.0));
  float hU = uGlassThickness * quintic(clamp(interiorAt(p + vec2(0.0, nStep), hs, rP) / bevel, 0.0, 1.0));
  vec2 grad = vec2(hR - hL, hU - hD) / (2.0 * nStep); // x 方向已包含 aspect 校正
  vec3 N = normalize(vec3(-grad, 1.0)); // 中心区域 grad = 0 → N = (0,0,1)

  // ---- 四、双界面折射（R/G/B 三路）----
  vec2 baseUV = vec2((uRectPos.x + localCss.x) / uViewport.x,
                     1.0 - (uRectPos.y + localCss.y) / uViewport.y);
  vec2 centerUV = baseUV + (vec2(0.0) - p) * (btnH / uViewport);
  vec2 rayG = traceUV(p, N, height, uIor, baseUV);
  vec2 rayR = traceUV(p, N, height, uIor - uDispersion, baseUV);
  vec2 rayB = traceUV(p, N, height, uIor + uDispersion, baseUV);

  // 边缘方向：由平滑高度法线的水平分量（p 空间 y 向上 → CSS y 向下）
  vec2 rimCss = vec2(N.x, -N.y);
  float rimLen = length(rimCss);
  rimCss = rimLen > 1e-4 ? rimCss / rimLen : vec2(0.0);
  vec2 rimUV = rimCss / uViewport; // 每 CSS 像素
  float rimAmt = uRimDisp * pow(1.0 - tH, 1.35); // 倒角带内的径向偏移量（CSS px）

  // ---- 五、三路光学采样权重（SDF 倒角带）----
  float wOuter = 1.0 - smoothstep(0.05, 0.40, tH);
  float wFace = smoothstep(0.52, 0.95, tH);
  float wInner = smoothstep(0.06, 0.38, tH) * (1.0 - smoothstep(0.50, 0.92, tH));
  float wSum = max(wFace + wInner + wOuter, 1e-4);

  // Face：opticalCenter + (uv - opticalCenter) * 0.975 轻微放大 + 少量绿色物理光路；高 LOD，无色散
  vec2 faceUV = centerUV + (baseUV - centerUV) * 0.975;
  faceUV = mix(faceUV, rayG, 0.22);
  vec3 cFace = textureLod(uBackdrop, clampUV(faceUV), uLodFace).rgb;

  // Inner：greenRayUV - rimDirection * rimDisplacement，较低 LOD，RGB 光路差只在这里与 Outer 出现
  vec2 innerShift = rimUV * rimAmt;
  vec3 cInner = vec3(
    textureLod(uBackdrop, clampUV(rayR - innerShift), uLodInner).r,
    textureLod(uBackdrop, clampUV(rayG - innerShift), uLodInner).g,
    textureLod(uBackdrop, clampUV(rayB - innerShift), uLodInner).b
  );

  // Outer：uv + rimDirection * rimDisplacement * 1.28（方向相反、允许越出玻璃边界），更高 LOD 柔化
  vec2 outerUV = baseUV + rimUV * rimAmt * 1.28;
  vec2 chromaR = rayR - rayG;
  vec2 chromaB = rayB - rayG;
  vec3 cOuter = vec3(
    textureLod(uBackdrop, clampUV(outerUV + chromaR), uLodOuter).r,
    textureLod(uBackdrop, clampUV(outerUV), uLodOuter).g,
    textureLod(uBackdrop, clampUV(outerUV + chromaB), uLodOuter).b
  );

  vec3 refracted = (cFace * wFace + cInner * wInner + cOuter * wOuter) / wSum;

  // ---- 六、BRDF：先完整折射背景 → 柔和阴影 + 染色（白/暖/主题色）→ 最后镜面反射 ----
  float tg = clamp(0.5 + 0.25 * (p.x / hs.x - p.y / hs.y), 0.0, 1.0);
  vec3 tint = mix(uTintA, uTintB, tg);
  float tAlpha = clamp(uTintAlpha * (1.0 + 0.10 * uHover - 0.05 * uPress - 0.30 * uDisabled), 0.0, 1.0);
  vec3 col = mix(refracted, tint, tAlpha);
  // 倒角处极轻的乳白散射（不是整圈白边）
  col = mix(col, vec3(1.0, 0.99, 0.96), clamp(uMilky * (1.0 - tH) * (1.0 + 0.4 * uHover), 0.0, 0.5));

  // 曲率权重 + outerBevelSupport：把直接高光、环境 Fresnel 限制在倒角外半段
  float curvature = smoothstep(0.02, 0.34, length(grad));
  float outerBevelSupport = 1.0 - smoothstep(0.12, 0.50, tH);
  float specWeight = clamp(curvature * outerBevelSupport * (1.0 + 0.35 * uHover) * (1.0 - 0.75 * uDisabled), 0.0, 1.0);

  vec3 V = vec3(0.0, 0.0, 1.0);
  float NdotV = max(dot(N, V), 1e-3);
  float rough = max(uRoughness, 0.02);
  float a = rough * rough;
  float a2 = a * a;
  vec3 F0 = vec3(pow((uIor - 1.0) / (uIor + 1.0), 2.0)); // ((IOR-1)/(IOR+1))^2 ≈ 0.035
  vec3 spec = vec3(0.0);

  // 四点掠射柔光阵列：绕相机缓慢旋转，xy≈0.94、z≈0.32~0.40，带轻微冷暖差
  for (int i = 0; i < 4; i++) {
    float fi = float(i);
    float ang = uTime * 0.24 + fi * 1.5707963 + 0.35;
    float lz = 0.34 + 0.02 * fi + 0.025 * sin(uTime * 0.17 + fi * 1.7);
    vec3 L = normalize(vec3(cos(ang) * 0.94, sin(ang) * 0.94, lz));
    vec3 H = normalize(L + V);
    float NdotL = max(dot(N, L), 0.0);
    float NdotH = max(dot(N, H), 0.0);
    float VdotH = max(dot(V, H), 0.0);
    // GGX / Trowbridge-Reitz NDF
    float den = NdotH * NdotH * (a2 - 1.0) + 1.0;
    float D = a2 / (3.14159265 * den * den);
    // Smith height-correlated visibility
    float lamV = NdotL * sqrt(NdotV * NdotV * (1.0 - a2) + a2);
    float lamL = NdotV * sqrt(NdotL * NdotL * (1.0 - a2) + a2);
    float Vis = 0.5 / (lamV + lamL + 1e-4);
    // Schlick Fresnel
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - VdotH, 5.0);
    // 冷暖差：0/2 暖（蒸栗色），1/3 冷（月白）
    vec3 lc = (mod(fi, 2.0) < 0.5) ? vec3(1.0, 0.93, 0.80) : vec3(0.86, 0.95, 1.0);
    spec += lc * D * Vis * NdotL * F;
  }

  // 环境 Fresnel 反射（高 LOD 背景），只作用于倒角外半段
  vec3 Rv = reflect(-V, N);
  vec2 envUV = baseUV + Rv.xy * (btnH / uViewport) * 1.6;
  vec3 env = textureLod(uBackdrop, clampUV(envUV), uLodOuter + 1.0).rgb;
  float fres = pow(1.0 - NdotV, 5.0);
  vec3 Fenv = F0 + (max(vec3(1.0 - rough), F0) - F0) * fres;
  col += env * Fenv * specWeight * uEnvGain;
  col += spec * specWeight * uSpecGain;
  // 键盘焦点 / 悬停时外沿的柔光亮线
  col += vec3(1.0, 0.97, 0.88) * (0.10 * uFocus + 0.035 * uHover) * outerBevelSupport;

  // ---- 外部柔和阴影（在玻璃之后，与玻璃按 alpha 合成）----
  vec2 shadowOffset = vec2(0.0, -0.045 - 0.012 * uHover);
  float sdS = sdRoundRect(p - shadowOffset, hs + 0.01, rP + 0.01);
  float shadow = 1.0 - smoothstep(-0.02, 0.13, sdS);
  float shA = shadow * uShadowStrength * (1.0 + 0.5 * uHover);
  vec3 shCol = vec3(0.008, 0.024, 0.010);

  float gA = mask;
  vec3 premul = col * gA + shCol * shA * (1.0 - gA);
  float alpha = gA + shA * (1.0 - gA);
  outColor = vec4(premul, alpha);
}
`
