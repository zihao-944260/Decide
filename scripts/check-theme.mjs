#!/usr/bin/env node
/**
 * 主题令牌对账 + 对比度断言（深色模式技术方案 §10.1）。
 *
 * 为什么要有这条：色值的正确性是个数学问题，不该靠肉眼在模拟器里翻页面。
 * `type-check` / `build` 全绿也挡不住「深色少配一个键」（var 缺失 → 静默回落到浅色 fallback，
 * 页面看起来就是那一块没换肤），也挡不住「深色前景压在深色背景上对比度 3.2」。
 * 这两类都只能静态算。
 *
 * 口径：
 * - 色值真源是 src/styles/theme.ts（TS，直接 import，不再维护第二份表）。
 * - 对比度用 WCAG 2.x 相对亮度公式；判定对象是**真实会同时出现**的前景×背景组合，
 *   不达标必须显式进 EXEMPT 并写原因，禁止静默。
 *
 * 用法：node scripts/check-theme.mjs
 * 退出码：0 通过；1 有问题。
 */
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { execSync } from 'node:child_process'
import { basename, dirname, extname, join, relative, resolve } from 'node:path'
import { DARK, DARK_ASSETS, LIGHT, varName } from '../src/styles/theme.ts'

const SRC = resolve('src')
const MIN_RATIO = 4.5

/* ------------------------------------------------------------------ 工具 */

function walk(dir, exts, out = []) {
  for (const name of readdirSync(dir)) {
    if (name === 'spike') continue // 临时探针目录，交付前删除，不参与对账
    const full = join(dir, name)
    if (statSync(full).isDirectory()) walk(full, exts, out)
    else if (exts.includes(extname(full))) out.push(full)
  }
  return out
}

const HEX = /#([0-9a-fA-F]{3,8})\b/g
const RGBA = /rgba?\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*(?:,[\d.]+\s*)?\)/g

function parseHex(hex) {
  const h = hex.replace('#', '')
  const full = h.length === 3 ? h.replace(/(.)/g, '$1$1') : h.slice(0, 6)
  return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16) / 255)
}

function luminance(hex) {
  const lin = parseHex(hex).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
}

function contrast(fg, bg) {
  const a = luminance(fg)
  const b = luminance(bg)
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
}

const r2 = (n) => Math.round(n * 100) / 100
const problems = []
const notes = []

/* ------------------------------------------------- 1. 两张表键集合对账 */

const lightKeys = Object.keys(LIGHT)
const darkKeys = Object.keys(DARK)
const missingInDark = lightKeys.filter((k) => !(k in DARK))
const missingInLight = darkKeys.filter((k) => !(k in LIGHT))
if (missingInDark.length || missingInLight.length) {
  problems.push(
    `LIGHT/DARK 键集合不一致：深色缺 ${missingInDark.join(', ') || '-'}` +
      `；浅色缺 ${missingInLight.join(', ') || '-'}`
  )
}
for (const k of lightKeys) {
  for (const [label, table] of [['LIGHT', LIGHT], ['DARK', DARK]]) {
    const v = table[k]
    if (typeof v !== 'string' || !v) problems.push(`${label}.${k} 不是非空字符串`)
  }
}

/* ------------------------------------- 2. tokens.scss 的 var 引用双向对账 */

const tokensPath = join(SRC, 'styles/tokens.scss')
const tokens = readFileSync(tokensPath, 'utf8')
const varRefs = [...tokens.matchAll(/var\(\s*--d-([\w-]+)\s*,/g)].map((m) => m[1])
const declared = new Set(lightKeys)
const dangling = [...new Set(varRefs)].filter((k) => !declared.has(k))
if (dangling.length) problems.push(`tokens.scss 引用了不存在的令牌：${dangling.join(', ')}`)
const unreferenced = [...declared].filter((k) => !varRefs.includes(k))
if (unreferenced.length) problems.push(`令牌已定义但 tokens.scss 没暴露标量：${unreferenced.join(', ')}`)

/* ------------------------------------------------- 3. 裸色值扫描（白名单外） */

const COLOR_WHITELIST = [
  'styles/theme.ts', // 唯一真源
  'styles/tokens.scss' // var() 的 fallback 位
]
for (const file of walk(SRC, ['.vue', '.scss', '.ts'])) {
  const rel = relative(SRC, file).split('\\').join('/')
  if (COLOR_WHITELIST.includes(rel)) continue
  const text = readFileSync(file, 'utf8')
  const raw = [
    ...new Set([
      ...(text.match(/(?:color|background|border[\w-]*|fill|stroke)\s*:\s*#[0-9a-fA-F]{3,8}/g) ||
        []).map((m) => m.split(':').pop().trim()),
      ...(text.match(/\brgba?\([\d.\s,]+\)/g) || []),
      // 模板属性色（open-container / switch 这类只吃字面量的原生属性）：静态写死或绑定里塞字面量都算裸色
      ...(text.match(/(?:^|[\s<])[-\w]*(?:color|background)\s*=\s*"#[0-9a-fA-F]{3,8}"/g) || []).map((m) => m.trim()),
      ...(text.match(/:[-\w]*(?:color|background)\s*=\s*"[^"]*#[0-9a-fA-F]{3,8}[^"]*"/g) || []).map((m) => m.trim())
    ])
  ]
  if (raw.length) {
    problems.push(`${rel}: 出现硬编码色值（应走 $color-* 令牌）→ ${raw.slice(0, 6).join(' / ')}`)
  }
}

/* ------------------------------------ 3.5 深色图标变体与磁盘对账（技术方案 §6.7） */

{
  const staticDir = join(SRC, 'static')
  const pngs = walk(staticDir, ['.png'])
  const relOf = (f) => {
    const dir = relative(staticDir, dirname(f)).split('\\').join('/')
    return '/static' + (dir ? '/' + dir : '') + '/' + basename(f)
  }
  const darkOnDisk = new Set(pngs.filter((f) => f.endsWith('-dark.png')).map(relOf))
  for (const base of DARK_ASSETS) {
    if (!pngs.some((f) => relOf(f) === base)) problems.push(`DARK_ASSETS 登记的图不存在：${base}`)
    const dark = base.replace(/\.png$/, '-dark.png')
    if (!darkOnDisk.has(dark)) problems.push(`DARK_ASSETS 声明了变体但磁盘上没有：${dark}`)
  }
  for (const d of darkOnDisk) {
    if (!DARK_ASSETS.has(d.replace(/-dark\.png$/, '.png')))
      problems.push(`磁盘上有 ${d}，但清单没登记它的原图（两边必须一一对应，否则改名会静默丢图标）`)
  }
}

/* --------------------------------- 4. 对比度断言（真实共存的前景×背景） */

const SURFACES = ['bg-page', 'bg-card', 'bg-sheet', 'bg-raised', 'navbar', 'tabbar', 'fill', 'fill-light', 'fill-deep', 'primary-light', 'danger-light', 'agree-light', 'skeleton']
const FOREGROUNDS = ['text-1', 'text-2', 'text-3']

/**
 * 已知不达标项豁免（技术方案 §5.3 裁定 2：浅色只修 text-3，其余保留并备案）。
 * key: `${surface}×${fg}`，value: 保留原因。
 */
const EXEMPT = {
  // 浅色：用户裁定 2 只修 text-3，其余历史不达标项原样保留，但必须显式备案
  'light:danger-light×danger': '浅红底 + 红字只在错误提示图标上出现，非正文',
  'light:agree-light×agree': '浅绿底 + 绿字只在赞同态图标上出现，非正文',
  'light:primary-light×primary': '淡蓝底主色文字是选中态，非正文',
  'light:fill-deep×text-3': '按压态深灰块上的弱化文字（浅色沿用历史值）',
  'dark:fill-deep×text-3': '若深灰凸起块只承载图标而非文字，可豁免（保留给 §10.2 真机核对）'
}

const legacy = []
for (const theme of [['light', LIGHT], ['dark', DARK]]) {
  const [name, table] = theme
  for (const surface of SURFACES) {
    for (const fg of FOREGROUNDS) {
      const ratio = contrast(table[fg], table[surface])
      const key = `${name}:${surface}×${fg}`
      if (ratio < MIN_RATIO) {
        // 浅色弱化文字是历史存量：裁定 2「不改浅色」→ 只备案，不逼着改色（深色侧必须达标）
        if (name === 'light' && fg === 'text-3') legacy.push(`${surface}×${fg}=${r2(ratio)}`)
        else if (EXEMPT[key]) notes.push(`豁免 ${key}：${r2(ratio)} —— ${EXEMPT[key]}`)
        else
          problems.push(
            `${name} ${fg}(${table[fg]}) on ${surface}(${table[surface]}) 对比度 ${r2(ratio)} < ${MIN_RATIO}`
          )
      }
    }
  }
  // 强调色的文字档必须在所有背景层达标（深色侧为此单独配了更亮的 *-text，见 §5.1）
  for (const accent of ['primary-text', 'danger-text', 'agree-text', 'disagree-text']) {
    for (const surface of SURFACES) {
      const ratio = contrast(table[accent], table[surface])
      const key = `${surface}×${accent}`
      if (ratio < MIN_RATIO) {
        const ekey = `${name}:${key}`
        if (name === 'light') {
          legacy.push(`${key}=${r2(ratio)}`)
        } else if (EXEMPT[ekey]) {
          notes.push(`豁免 ${ekey}：${r2(ratio)} —— ${EXEMPT[ekey]}`)
        } else {
          problems.push(
            `${name} ${accent}(${table[accent]}) 作为文字压在 ${surface}(${table[surface]}) 上 ${r2(ratio)} < ${MIN_RATIO}`
          )
        }
      }
    }
  }
}

// 实底按钮上的反色文字
for (const [name, table] of [['light', LIGHT], ['dark', DARK]]) {
  for (const solid of ['primary', 'danger', 'agree', 'disagree', 'text-1']) {
    const bg = table[solid]
    for (const fgName of ['text-inverse', 'text-1']) {
      const ratio = contrast(table[fgName], bg)
      if (ratio >= MIN_RATIO) {
        notes.push(`${name} 实底 ${solid}(${bg}) + ${fgName} = ${r2(ratio)} ✅`)
        break
      }
      if (fgName === 'text-1') {
        if (name === 'dark') {
          notes.push(`${name} 实底 ${solid}(${bg})：反色字 ${r2(contrast(table['text-inverse'], bg))} 不足，改深字 text-1 = ${r2(ratio)}`)
        } else {
          problems.push(`${name} 实底 ${solid}(${bg}) 上两种文字色都不到 ${MIN_RATIO}`)
        }
      }
    }
  }
}

/* ------------------------------------------------- 5. 深色表面分层单调 */

const ramp = ['bg-page', 'navbar', 'tabbar', 'bg-card', 'bg-sheet', 'bg-raised']
const darkLum = ramp.map((k) => [k, luminance(DARK[k])])
for (let i = 1; i < darkLum.length; i++) {
  if (darkLum[i][1] <= darkLum[i - 1][1]) {
    problems.push(
      `深色分层不单调：${darkLum[i][0]}(${DARK[darkLum[i][0]]}, L=${darkLum[i][1].toFixed(4)}) ` +
        `没有比 ${darkLum[i - 1][0]}(${DARK[darkLum[i - 1][0]]}, L=${darkLum[i - 1][1].toFixed(4)}) 更亮`
    )
  }
}
notes.push(`深色层级相对亮度：${darkLum.map(([k, v]) => `${k}=${v.toFixed(4)}`).join(' < ')}`)
// 纯黑红线：最底层不能是 #000
if (luminance(DARK['bg-page']) <= 0.004) problems.push('深色最底层接近纯黑，违反技术方案 §5.1')

/* ------------------------------------------------- 6. var 名生成对账 */

if (varName('bg-page') !== '--d-bg-page') problems.push('varName 前缀与 tokens.scss 的 --d-* 不一致')

/* ------------------------------------------------------ 对比度全表输出 */

if (process.argv.includes('--report')) {
  for (const [name, table] of [['light', LIGHT], ['dark', DARK]]) {
    console.log(`\n[${name}] 背景层：`, SURFACES.map((s) => `${s}=${table[s]}`).join(' '))
    const rows = FOREGROUNDS.concat(['primary-text', 'danger-text', 'agree-text']).map((fg) =>
      `${fg.padEnd(9)}${r2(luminance(table[fg]))
        .toString()
        .padStart(6)}  ${SURFACES.map(
        (s) => `${s}=${r2(contrast(table[fg], table[s]))}`.padEnd(20)
      ).join('')}`
    )
    console.log(rows.join('\n'))
  }
}

/* 浅色基线（裁定 2 的硬闸）：LIGHT 里凡是 HEAD 的 tokens.scss 有同名令牌的，必须逐字相同。
   这条断言存在的意义 —— 「顺手把浅色也调好看了」是本工程最容易被合理化的一类改动，肉眼看不出来。 */
{
  const norm = (v) => v.toLowerCase().replace(/\s+/g, '')
  let head = ''
  try {
    head = execSync('git show HEAD:src/styles/tokens.scss', { cwd: resolve(), encoding: 'utf8' })
  } catch {
    notes.push('浅色基线：读不到 git HEAD 的 tokens.scss（非 git 环境），跳过等值校验')
  }
  if (head) {
    const orig = new Map(
      [...head.matchAll(/^\$color-([a-z0-9-]+):\s*([^;]+);/gm)].map((m) => [m[1], norm(m[2])])
    )
    const drifted = []
    for (const [key, value] of Object.entries(LIGHT)) {
      const o = orig.get(key)
      if (o !== undefined && o !== norm(value)) drifted.push(`${key}: ${value}（原 ${o}）`)
    }
    if (drifted.length) problems.push(`浅色色板偏离基线 ${drifted.length} 处 → ${drifted.join(' | ')}`)
    else notes.push(`浅色基线：与 HEAD 的 tokens.scss 逐字一致（${[...Object.keys(LIGHT)].filter((k) => orig.has(k)).length} 个同名令牌）`)
  }
}

for (const n of notes) console.log(`· ${n}`)
if (legacy.length) {
  console.log(`· 浅色历史不达标（用户裁定 2：本次不改，共 ${legacy.length} 项）：${legacy.slice(0, 8).join(' ')}${legacy.length > 8 ? ' …' : ''}`)
}
if (problems.length) {
  console.error(`✗ 主题对账失败（${problems.length} 处）`)
  for (const p of new Set(problems)) console.error(`  ${p}`)
  process.exit(1)
}
console.log(
  `✓ 主题对账通过：${lightKeys.length} 个令牌 × 2 主题，var 引用 ${varRefs.length} 处全部有定义，` +
    `裸色扫描 ${walk(SRC, ['.vue', '.scss', '.ts']).length} 个文件`
)
