/**
 * 全局唯一色值真源（深色模式技术方案 §4）。
 *
 * 为什么色值定义在 TS 而不是只留在 tokens.scss：
 * 1. `open-container` 的 closed-color / page-meta 的 background-color / TEXT_COLORS / tabbar 图标
 *    这些**只吃字面量、不吃 var()** 的地方必须能在 JS 里拿到当前主题的色值；
 * 2. `scripts/check-theme.mjs` 要直接 import 这张表跑 WCAG 对比度与分层单调断言，
 *    写在 SCSS 里就得再维护一份，两份迟早对不上。
 *
 * tokens.scss 的 $color-* 标量全部改名成 var(--d-*, 浅色 fallback)，
 * 于是 319 处既有引用一行不动就能跟随主题；fallback 一律取浅色，
 * 这样变量注入缺失（漏绑根容器）时退化成现有视觉，而不是黑屏。
 */

export type ThemeName = 'light' | 'dark'
export type ThemeTokens = Record<string, string>

/** 浅色：与工程原有色板逐字一致（裁定 2：不改浅色任何色值，含 text-3） */
export const LIGHT: ThemeTokens = {
  primary: '#2b6de8',
  'primary-light': '#eaf1fe',
  // 强调色分两档：*-text 是**文字**专用（浅色侧沿用原值，深色侧必须抬亮到 4.5 以上，见 §5.2）
  'primary-text': '#2b6de8',
  danger: '#e8544b',
  'danger-text': '#e8544b',
  'danger-light': '#fdeceb',
  agree: '#2bb673',
  'agree-text': '#2bb673',
  'agree-light': '#e9f7f0',
  disagree: '#e8544b',
  'disagree-text': '#e8544b',
  'text-1': '#1a1d24',
  'text-2': '#52586a',
  'text-3': '#8a8f99',
  'text-inverse': '#ffffff',
  border: '#ebedf2',
  'bg-page': '#f5f6f8',
  'bg-card': '#ffffff',
  'bg-sheet': '#ffffff',
  'bg-raised': '#ffffff',
  navbar: '#ffffff',
  tabbar: '#ffffff',
  fill: '#f2f3f5',
  'fill-light': '#f7f8fa',
  'fill-deep': '#e6e8ec',
  mask: 'rgba(0, 0, 0, 0.45)',
  'toast-bg': 'rgba(0, 0, 0, 0.75)',
  skeleton: '#f2f3f5',
  'skeleton-hi': 'rgba(255, 255, 255, 0.75)',
  'skeleton-edge': 'rgba(255, 255, 255, 0)',
  'img-scrim': 'rgba(0, 0, 0, 0)',
  'shadow-card': '0 4rpx 16rpx rgba(0, 0, 0, 0.04)',
  'shadow-popup': '0 -4rpx 24rpx rgba(0, 0, 0, 0.06)',
  'shadow-tabbar': '0 2rpx 6rpx rgba(26, 29, 36, 0.06), 0 12rpx 32rpx rgba(26, 29, 36, 0.2)'
}

/**
 * 深色：背景深灰不纯黑，表面四层逐级变亮（§5.1），彩色一律提亮到对比度 ≥ 4.5。
 * 顺序与 LIGHT 完全一致，键对账由 check-theme.mjs 断言。
 */
export const DARK: ThemeTokens = {
  primary: '#5b93ff',
  'primary-light': '#1b2740',
  'primary-text': '#84b0ff',
  danger: '#ff6b62',
  'danger-text': '#ff9a93',
  'danger-light': '#3a2024',
  agree: '#3fcf8e',
  'agree-text': '#3fcf8e',
  'agree-light': '#183328',
  disagree: '#ff6b62',
  'disagree-text': '#ff9a93',
  'text-1': '#eceef2',
  'text-2': '#b9c0cd',
  'text-3': '#a9b3c2',
  'text-inverse': '#0f1216',
  border: '#333a45',
  'bg-page': '#16181d',
  'bg-card': '#202429',
  'bg-sheet': '#2a2f37',
  'bg-raised': '#343a44',
  navbar: '#1b1f25',
  tabbar: '#1e222a',
  fill: '#343a44', // 深色下 hover 必须比 sheet 亮，否则按下去没有反馈
  'fill-light': '#23272e',
  'fill-deep': '#3a414c',
  mask: 'rgba(0, 0, 0, 0.62)',
  'toast-bg': 'rgba(226, 230, 238, 0.92)',
  skeleton: '#23272e',
  'skeleton-hi': 'rgba(255, 255, 255, 0.09)',
  'skeleton-edge': 'rgba(255, 255, 255, 0)',
  'img-scrim': 'rgba(0, 0, 0, 0.15)',
  'shadow-card': '0 4rpx 16rpx rgba(0, 0, 0, 0.35)',
  'shadow-popup': '0 -4rpx 24rpx rgba(0, 0, 0, 0.5)',
  'shadow-tabbar': '0 2rpx 6rpx rgba(0, 0, 0, 0.4), 0 12rpx 32rpx rgba(0, 0, 0, 0.55)'
}

export const PALETTE: Record<ThemeName, ThemeTokens> = { light: LIGHT, dark: DARK }

/** CSS 变量名：--d-<token> */
export function varName(token: string): string {
  return `--d-${token}`
}

/** 页面根节点 :style 用的变量声明串（技术方案 §2：注入点就是页面根容器，不是 page-style） */
export function varsStyle(name: ThemeName): string {
  const table = PALETTE[name]
  let out = ''
  for (const key of Object.keys(table)) out += `${varName(key)}:${table[key]};`
  return out
}

/**
 * 有深色变体的本地图（tabbar / 编辑器工具栏的线性图标）。
 *
 * 写成显式清单而不是「一律拼 `-dark`」：漏生成变体时拼出来的路径是 404，图标会静默变成空白，
 * 比留着旧色更难发现。清单与磁盘的对账由 `scripts/check-theme.mjs` 断言（两边都不许多）。
 */
export const DARK_ASSETS: ReadonlySet<string> = new Set([
  '/static/editor/align-center-on.png',
  '/static/editor/align-center.png',
  '/static/editor/align-justify-on.png',
  '/static/editor/align-justify.png',
  '/static/editor/align-left-on.png',
  '/static/editor/align-left.png',
  '/static/editor/align-right-on.png',
  '/static/editor/align-right.png',
  '/static/editor/image.png',
  '/static/editor/indent-in.png',
  '/static/editor/indent-out.png',
  '/static/editor/redo.png',
  '/static/editor/trash.png',
  '/static/editor/undo.png',
  '/static/tabbar/home-active.png',
  '/static/tabbar/home.png',
  '/static/tabbar/idea-active.png',
  '/static/tabbar/idea.png',
  '/static/tabbar/user-active.png',
  '/static/tabbar/user.png'
])

/** 深色模式下取 `-dark` 变体；无变体的图（内容图、头像）原样返回 */
export function themeAsset(path: string, theme: ThemeName): string {
  return theme === 'dark' && DARK_ASSETS.has(path) ? path.replace(/\.png$/, '-dark.png') : path
}

/**
 * 十六进制色 → rgba()。行内样式只吃字面量，波锋软边的外圈需要「同色全透明」这一档，
 * 而 CSS 的 transparent 是黑色透明，边沿会渗出一圈黑，所以必须用同色 rgba。
 */
export function alpha(hex: string, a: number): string {
  const h = hex.replace('#', '')
  const full =
    h.length === 3
      ? h
          .split('')
          .map((c) => c + c)
          .join('')
      : h.slice(0, 6)
  const n = parseInt(full, 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`
}
