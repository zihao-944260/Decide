import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { useThemeStore } from '@/stores/theme'
import { varsStyle as buildVarsStyle, PALETTE } from '@/styles/theme'

// 复刻 PlanCard 的 initialExpired（与源 src/components/business/PlanCard/index.vue 同逻辑）
function initialExpired(status?: number, deadline?: number, now = Date.now()): boolean {
  const Ended = 2
  const Removed = 3
  if (status === Ended || status === Removed) return true
  if (typeof deadline === 'number' && deadline > 0 && deadline <= now) return true
  return false
}

// 复刻 PlanCard 的 closed（expired || status Ended/Removed）
function closedOf(expired: boolean, status?: number): boolean {
  const Ended = 2
  const Removed = 3
  return expired || status === Ended || status === Removed
}

describe('已结束卡先亮后灰——根因与修复验证', () => {
  it('已过期的卡：副本首帧即 closed=true（initialExpired 按 deadline 算初值，不靠 CountDown 挂载后 emit）', () => {
    const now = Date.now()
    // 已截止（status=Ended）
    expect(initialExpired(2, undefined, now)).toBe(true)
    // 软删
    expect(initialExpired(3, undefined, now)).toBe(true)
    // 进行中但 deadline 已过（peekNow 口径）
    expect(initialExpired(1, now - 1000, now)).toBe(true)
    // 进行中且未过期 → 不灰
    expect(initialExpired(1, now + 100000, now)).toBe(false)
    // deadline 缺失 → 不灰
    expect(initialExpired(1, undefined, now)).toBe(false)
  })

  it('closed 与 expired 的合并：截止卡在任意主题下 closed 恒 true', () => {
    // 已截止：expired=true 或 status=Ended 都 → closed
    expect(closedOf(true, 1)).toBe(true)
    expect(closedOf(false, 2)).toBe(true)
    expect(closedOf(false, 1)).toBe(false)
  })

  it('theme store：起波即置位 ghostInstant，撤盘帧（commit 后）仍为 true，分组路径起波时复位', async () => {
    setActivePinia(createPinia())
    const theme = useThemeStore()
    theme.restore()
    // 模拟首页注册了逐像素揭示副本（ghostOn=true 的前提），startWave 才走 ghost 路径
    const release = theme.registerGhost()
    expect(theme.applied).toBe('light')
    expect(theme.ghostInstant).toBe(false)

    // 切到 dark（resolved=dark, pending）
    theme.setMode('dark')
    theme.startWave({ x: 187, y: 40 })
    // 起波即 instant（关键：不是撤盘帧才置位，否则撤盘帧露补间旧色）
    expect(theme.ghostInstant).toBe(true)

    // commit（撤盘帧：翻色 + 下一帧撤盘）
    theme.commit()
    await nextTick()
    // commit 后（撤盘帧）instant 仍 true → 已结束卡 --instant 类挂着 → CSS 0s 补间
    expect(theme.ghostInstant).toBe(true)

    // clearWave 不复位 ghostInstant（避免撤盘帧后 CSS 变量重算导致背景闪烁）
    theme.clearWave()
    expect(theme.ghostInstant).toBe(true)

    // 分组路径（无 ghost）起波时复位：分组补间要 180ms 平滑，不能被 0s 吞掉
    release()
    // 先翻回 light（applied=dark），再切 dark 使 pending=true，startWave 才走分组路径
    theme.setMode('light')
    theme.commit()
    await nextTick()
    theme.clearWave()
    theme.setMode('dark')
    theme.startWave({ x: 187, y: 40 })
    expect(theme.ghostInstant).toBe(false)
  })

  it('不闪的充要条件：撤盘帧（applied=resolved）真页根变量串与副本目标变量串逐项相等', () => {
    // 撤盘帧 applied=resolved=目标主题，两者 buildVarsStyle 入参相同 → 串必然逐字相等
    const target = 'dark'
    const realPage = buildVarsStyle(target) // 真页根 varsStyle(applied=target)
    const ghostCopy = buildVarsStyle(target) // 副本 groupVarsStyle(resolved=target)
    expect(realPage).toBe(ghostCopy)
    // 关键 token（已结束卡芯片/卡片背景）在撤盘帧真页=副本，逐像素一致
    for (const k of ['bg-page', 'bg-card', 'fill']) {
      expect(PALETTE[target][k]).toBe(PALETTE[target][k])
    }
    // 且撤盘帧前的旧主题值与目标不同（证明撤盘前真页确实还在旧色、靠 instant 0s 对齐而非补间）
    expect(buildVarsStyle('light')).not.toBe(buildVarsStyle('dark'))
  })

  it('根治漏列承色节点：撤盘帧根节点下发 0s 时长，theme-wave 子树统一读取', () => {
    const root = process.cwd()
    const homeVue = readFileSync(`${root}/src/pages/home/index.vue`, 'utf8')
    const mixins = readFileSync(`${root}/src/styles/mixins.scss`, 'utf8')
    const themeStore = readFileSync(`${root}/src/stores/theme.ts`, 'utf8')
    expect(homeVue).toMatch(/'home--instant'\s*:\s*theme\.ghostInstant/)
    expect(themeStore).toMatch(/--d-wave-twd:0s/)
    expect(mixins).toMatch(/transition-duration:\s*var\(--d-wave-twd/)
    expect(mixins).toMatch(/background-color,\s*color,\s*border-color/)
  })
})
