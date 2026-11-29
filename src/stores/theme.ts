import { defineStore } from 'pinia'
import { onShow, onHide } from '@dcloudio/uni-app'
import { computed, getCurrentInstance, nextTick, onScopeDispose, reactive, ref, watch } from 'vue'
import type { ComputedRef } from 'vue'
import {
  alpha as withAlpha,
  PALETTE,
  themeAsset,
  varsStyle as buildVarsStyle,
  type ThemeName,
  type ThemeTokens
} from '@/styles/theme'

export type ThemeMode = 'light' | 'dark'

const MODE_KEY = 'd-theme-mode'
const ANIMATE_KEY = 'd-theme-animate'

/** 波锋从开关扫到视口对角的时间，与 tokens.scss 的 $duration-wave 同值 */
const WAVE_MS = 850
/** 渐变半径步进间隔（~30fps）：波是 JS 写行内样式驱动的，mini program 没有 rAF */
const STEP_MS = 33
/** 撤盘(commit)比波扫满早多少：撤盘那一刻圆盘刚好铺满，留一点收尾余量 */
const COMMIT_LEAD = 40
/**
 * 撤盘(commit)与 clearWave 之间的间隔：同一 setData 里撤盘+翻色渲染成「先撤盘、下一帧才翻色」，
 * 撤盘那一瞬真页卡片背景还是旧主题 var(--d-bg-card)，出现「先亮后灰」的跳变（实测 74.8→34.0）。
 * 所以撤盘后给一帧时间让翻色落地，再清 wave 状态。
 */
const COMMIT_TO_CLEAR = 66
/**
 * 波锋软边宽度（px）。参考视频逐像素实测是**硬边**（亮度 189→21 落在 1px 内，三行都是 1–3px），
 * 不是宽羽化；这里只留一点抗锯齿余量，免得半径每 STEP_MS 跳一档时边缘出现锯齿。
 */
const EDGE_AA = 8

/** 视口坐标矩形（boundingClientRect 的返回口径） */
type Rect = { x: number; y: number; w: number; h: number }

/**
 * 主题状态（深色模式技术方案 §8）。
 *
 * 只做「状态 + 派生 + 波浪时序」，不碰渲染。关键是 resolved 与 applied 分开：
 * applied 是页面上**已经生效**的主题，波浪结束（波扫满视口）那一帧才 commit() 翻 applied。
 * 转场期间页面底色由根容器自己的 background-image 径向渐变逐帧推进（背景天然画在内容之下，
 * 所以内容不会被遮罩盖住），内容分组则由 sweepStyle(id) 到点下发目标主题变量 —— 两条合起来
 * 才是「圆扫过的区域已经是新主题」，而不是「一个实心盘压过去最后统一跳色」。
 * 关掉动效时 resolved 由 watch 直接同步到 applied —— 无动画退化成一改变量，不是另一条代码路径。
 */
export const useThemeStore = defineStore('theme', () => {
  const mode = ref<ThemeMode>('light')
  const animate = ref(true)
  const applied = ref<ThemeName>('light')

  const resolved = computed<ThemeName>(() => mode.value)
  const pending = computed(() => resolved.value !== applied.value)
  const tokens = computed<ThemeTokens>(() => PALETTE[applied.value])
  /** 页面根节点 :style 用的变量声明串 —— 本环境唯一有效的注入通道（技术方案 §2） */
  const varsStyle = computed(() => buildVarsStyle(applied.value))
  /** page-meta / open-container 这类只吃字面量的原生色 */
  const backgroundHex = computed(() => PALETTE[applied.value]['bg-page'])
  const cardHex = computed(() => PALETTE[applied.value]['bg-card'])
  /** page-meta 的下拉背景文字色：深色底要浅色字，否则回弹区看不见 */
  const windowTextStyle = computed(() => (applied.value === 'dark' ? 'light' : 'dark'))
  /** 本地图的主题化路径：深色下取 `-dark` 变体（无变体则原样），见 §6.7 */
  function asset(path: string): string {
    return themeAsset(path, applied.value)
  }

  /** 圆盘副本专用：目标主题的图标（圆盘期间 applied 还停在旧主题，asset 走的是 applied） */
  function targetAsset(path: string): string {
    return themeAsset(path, resolved.value)
  }

  /** 波浪渐变填充色 = 目标主题的页面底色（行内样式只吃字面量，不吃 var） */
  const targetBackgroundHex = computed(() => PALETTE[resolved.value]['bg-page'])

  /* ------------------------------------------------------------------ 波浪 */

  const waveOn = ref(false)
  /** 开关图标与波浪同帧起播；先渲染一帧旧图形，确保真实页和副本从同一状态开始过渡 */
  const iconMorphStarted = ref(false)
  const waveRadius = ref(0)
  const waveX = ref(0)
  const waveY = ref(0)
  /** ghost 路径由原生 theme-wave 组件驱动；这里只保存起波时的目标半径 */
  const waveTargetRadius = ref(0)
  /** 分组 id → 该分组是否已被波扫到（扫到即下发目标主题变量） */
  const swept = reactive<Record<number, boolean>>({})
  /**
   * 一个主题波分组：量自身矩形的函数、最近一次量到的视口矩形、量取时的滚动偏移、是否吸边。
   *
   * `rect` 是波浪**唯一**的延迟来源——波上不测量：实测一次波浪里 10 个分组同时发
   * boundingClientRect 要 420ms 以上，等它们就等于把波锋冻住，内容层整体落到波尾一起跳色
   * （被否掉的形态）。缓存两份：登记时（首波就有值）+ 每波结束后（下一波用的是刚量的）。
   * `fixed` 决定滚动折算：流内节点的视口位置随滚动移动，吸边节点（tabbar、发布浮层）不会。
   */
  type Group = {
    measure: () => Promise<Rect | null>
    rect: Rect | null
    scroll: number
    fixed: boolean
  }

  const groups = new Map<number, Group>()
  let groupSeq = 0
  let waveTimers: ReturnType<typeof setTimeout>[] = []
  let waveStep: ReturnType<typeof setInterval> | null = null
  let ghostDoneTimer: ReturnType<typeof setTimeout> | null = null
  /** 分组 id → 该分组的换色定时器（矩形缓存可能过期，量准后要重排） */
  const flipTimers = new Map<number, ReturnType<typeof setTimeout>>()
  /** 最近一次读到的滚动偏移：波浪第一帧就按它排延迟，随后用实测值校正 */
  let knownScroll = 0

  /** 缓存矩形 → 当前滚动下的视口矩形（吸边节点不随滚动移动） */
  function rectNow(g: Group, scroll: number): Rect | null {
    if (!g.rect) return null
    return g.fixed
      ? g.rect
      : { x: g.rect.x, y: g.rect.y - (scroll - g.scroll), w: g.rect.w, h: g.rect.h }
  }

  /** 量矩形时把滚动偏移一起取回，缓存才折算得动 */
  async function measureWithScroll(
    g: Group
  ): Promise<{ rect: Rect | null; scroll: number } | null> {
    const [rect, scroll] = await Promise.all([g.measure(), readScrollY()])
    if (!rect) return null
    return { rect, scroll }
  }

  /** 重量一个分组的缓存矩形；查询失败保持旧值 */
  function refreshSweep(id: number): void {
    const g = groups.get(id)
    if (!g) return
    measureWithScroll(g)
      .then((res) => {
        if (!res || groups.get(id) !== g) return
        g.rect = res.rect
        g.scroll = res.scroll
        knownScroll = res.scroll
      })
      .catch(() => {})
  }

  function refreshCaches(): void {
    for (const id of [...groups.keys()]) refreshSweep(id)
  }

  function registerSweep(measure: () => Promise<Rect | null>, fixed: boolean): number {
    const id = ++groupSeq
    groups.set(id, { measure, rect: null, scroll: 0, fixed })
    refreshSweep(id)
    return id
  }

  function unregisterSweep(id: number): void {
    groups.delete(id)
    delete swept[id]
  }

  /** 分组根节点的 :style —— 未扫到返回空串（继续继承页面根的旧主题变量） */
  function sweepStyle(id: number): string {
    return swept[id] ? groupVarsStyle.value : ''
  }

  /** 目标主题的变量串：分组被波扫到时整棵子树覆盖，比逐个属性写过渡确定 */
  const groupVarsStyle = computed(() => buildVarsStyle(resolved.value))

  /* --------------------------------------------------- ghost：逐像素揭示圆盘 */

  /**
   * 分组换色的天花板就写在上面：自定义属性按**子树**继承，波锋扫过一张卡的左半边，
   * 那半边不会先换色 —— 逐像素揭示必须有**第二份渲染**（浏览器用 View Transitions 的
   * 页面快照干这件事，mini program 没有快照可用：takeSnapshot 导出挂死、`mode="picture"`
   * 直接把页面打回加载态，两条都实测过，见兼容清单 §2.6）。
   *
   * 所以这层是「页面数据再渲染一遍 + 绑目标主题变量」，装进一个随波锋长大的
   * `border-radius: 50% + overflow: hidden` 圆盘里 —— 裁剪在 Skyline 实测生效
   * （/tmp/spike-mp 弦长 389.5 / 346.0 / 346.5 / 173.8 vs 理论 400 / 346.4 / 346.4 / 174.4，
   * 两份副本的 DOM 偏移逐位相同，边缘 0–2px 硬边，与参考视频实测的 1–3px 同规格）。
   *
   * 页面注册了这层，startWave 就走圆盘路径：分组不翻、根容器渐变不画，圆盘是画面上唯一在动的东西；
   * 铺满视口那一帧 commit() 与撤盘写在同一个 setData 里 —— 撤掉圆盘时底下那页已经是新主题，不会二次跳色。
   */
  let ghostLayers = 0
  const ghostOn = ref(false)
  /**
   * ghost 撤盘前一刻置位：真页 navbar/tabbar 是吸边 fixed 分组，撤盘帧若还在 180ms 补间中会露旧色。
   * 撤盘时圆盘已铺满整个视口（无「盘外区域」），让真页 instant 对齐目标色，与盘逐像素一致、零跳色。
   * 逐像素揭示在盘扫描期由盘内副本完成，instant 只在撤盘那一帧起作用，不破坏「圆扫过才切换」。
   */
  const ghostInstant = ref(false)
  /** 圆盘里的副本按视口尺寸摆，宽高在起波时读一次（同一份数据也喂 coverRadius） */
  const viewport = reactive({ w: 375, h: 667 })

  /** 登记一层圆盘，返回释放函数（幂等：释放两次只扣一次） */
  function registerGhost(): () => void {
    ghostLayers += 1
    let released = false
    return () => {
      if (released) return
      released = true
      ghostLayers = Math.max(0, ghostLayers - 1)
    }
  }

  /** 圆心纵坐标：waveY 是根容器坐标（页面文档滚动过多少就偏多少），fixed 圆盘要的是视口坐标 */
  const ghostCenterY = computed(() => waveY.value - knownScroll)

  const ghostVisible = computed(() => ghostOn.value)

  /**
   * 根容器的波浪层。radial-gradient 在 Skyline 实测生效（含行内自定义属性半径），
   * 且背景画在元素内容之下 —— 所以不需要独立圆盘节点、也不需要一个「不遮内容」的 z 序
   * （spike z2：z-index:-1 的圆盘整个不渲染，绿像素 1/65195）。
   * 实心到 r−EDGE_AA、透明到 r，波锋因此是一条硬边（只留 EDGE_AA 的抗锯齿软边）；r 每 STEP_MS 递增一次。
   * 页面注册了 ghost 圆盘时这一层不画 —— 那时视口里唯一的圆就是副本本身，底下一层渐变只会多算不用。
   */
  const rootWaveStyle = computed(() => {
    if (!waveOn.value || ghostOn.value) return ''
    const r = waveRadius.value
    const hex = targetBackgroundHex.value
    const solid = Math.max(0, r - EDGE_AA)
    return (
      `background-image: radial-gradient(circle ${r}px at ${waveX.value}px ${waveY.value}px, ` +
      `${hex} 0, ${hex} ${solid}px, ${withAlpha(hex, 0)} ${r}px)`
    )
  })

  /** 页面根节点绑这一个：主题变量 + 波浪渐变 */
  // 撤盘帧整页 instant：ghostInstant 时根下发 --d-wave-twd: 0s，@theme-wave 的 transition-duration
  // 读此变量，子树所有承色节点（含已结束卡芯片/卡片/进度条）一并 0s，逐像素对齐盘内目标色。
  // 不用 `.a *` 通配（Skyline 下 `*` 失效），也不用逐节点列 --instant（列漏就闪）。
  const rootStyle = computed(() => {
    let s = varsStyle.value
    if (rootWaveStyle.value) s += `;${rootWaveStyle.value}`
    if (ghostInstant.value) s += `;--d-wave-twd:0s`
    return s
  })

  /** 原点到视口最远角的斜边：r 到这里时新主题铺满整个视口（副本/渐变都用这一个口径） */
  function coverRadius(x: number, y: number): number {
    const w = viewport.w
    const h = viewport.h
    return Math.sqrt(Math.max(x, w - x) ** 2 + Math.max(y, h - y) ** 2)
  }

  /** 起波前读一次视口尺寸：圆盘副本的盒子和斜边半径共用 */
  function readViewport(): void {
    const info = uni.getSystemInfoSync()
    viewport.w = info.windowWidth || 375
    viewport.h = info.windowHeight || 667
  }

  function clearWave(): void {
    waveTimers.forEach(clearTimeout)
    waveTimers = []
    flipTimers.forEach(clearTimeout)
    flipTimers.clear()
    if (waveStep !== null) {
      clearInterval(waveStep)
      waveStep = null
    }
    if (ghostDoneTimer !== null) {
      clearTimeout(ghostDoneTimer)
      ghostDoneTimer = null
    }
    Object.keys(swept).forEach((k) => delete swept[Number(k)])
    waveOn.value = false
    iconMorphStarted.value = false
    waveRadius.value = 0
    waveTargetRadius.value = 0
    ghostOn.value = false
    // 不复位 ghostInstant：撤盘帧后真页所有承色已等于目标色，0s 补间与 180ms 补间视觉无差异；
    // 若此处复位为 false，rootStyle 的 --d-wave-twd 从 0s 变回 180ms，Skyline 重算所有 @theme-wave
    // 节点的 transition-duration，那一帧就是用户看到的「整体背景闪一下」。下次 startWave 会重新置位。
    refreshCaches()
  }

  /**
   * 分组矩形 → 换色延迟。距离一律在**视口坐标**里算：眼睛读的是「圆扫过这块屏幕」，
   * 吸边节点本来就钉在屏幕上，流内节点先按当前滚动折算成视口位置。
   * 眼睛读到的「波锋」是软边的**中点**（50% 处），它落在 r − EDGE_AA/2，所以带中点扫到距离 d
   * 时的半径是 r = d + EDGE_AA/2 —— 内容换色要和可见边界同步，不能等边界过去了才补。
   */
  function delayFor(rect: Rect | null, origin: { x: number; y: number }, r: number): number {
    if (!rect) return WAVE_MS
    const dx = rect.x + rect.w / 2 - origin.x
    const dy = rect.y + rect.h / 2 - origin.y
    const d = Math.sqrt(dx * dx + dy * dy) + EDGE_AA / 2
    return Math.min(WAVE_MS, Math.max(0, Math.round((d / r) * WAVE_MS)))
  }

  /** 排一次分组换色：已经扫过的立刻翻，还没扫到的按剩余时间翻 */
  function scheduleFlip(
    id: number,
    g: Group,
    origin: { x: number; y: number },
    scroll: number,
    r: number,
    started: number
  ): void {
    if (swept[id]) return
    const prev = flipTimers.get(id)
    if (prev !== undefined) clearTimeout(prev)
    const at = delayFor(rectNow(g, scroll), origin, r)
    flipTimers.set(
      id,
      setTimeout(
        () => {
          flipTimers.delete(id)
          if (groups.has(id)) swept[id] = true
        },
        Math.max(0, at - (Date.now() - started))
      )
    )
  }

  /**
   * 播一次波浪。origin 用视口坐标（导航栏里的开关中心）。
   * 波浪路径上只有一次滚动查询：分组延迟全部来自矩形缓存（登记时与每波结束后量的），
   * 于是波锋不被测量冻住，近处分组的换色落在波锋附近而不是波尾。
   */
  function startWave(origin: { x: number; y: number }): void {
    if (waveOn.value || resolved.value === applied.value) return
    readViewport()
    waveX.value = origin.x
    waveY.value = origin.y + knownScroll
    waveRadius.value = 0
    const r = coverRadius(origin.x, origin.y)
    waveTargetRadius.value = r

    waveOn.value = true
    iconMorphStarted.value = false
    // 有页面挂了圆盘副本就走逐像素揭示：分组不翻、根容器不画渐变，整页只等 commit 那一帧
    ghostOn.value = ghostLayers > 0
    // instant 从起波就置位（不是撤盘帧才置）：
    // 撤盘前真页与盘内副本都在 850ms 波里——副本要画成目标色，真页被盘盖着看不见。
    // 若 instant 拖到撤盘帧才下发，撤盘帧那 1 帧真页/副本的承色还停在补间中的旧色，
    // 已截止卡片就出现「先亮（旧色）后灰（目标色）」的跳变（实测撤盘前 74.8 → 撤盘后 34.0）。
    // 起波就置位，整个波期间承色全 0 补间，撤盘帧逐像素连续。分组路径无 ghost，保持 false。
    if (ghostOn.value) {
      ghostInstant.value = true
    } else {
      // 上一波若走了 ghost 路径，clearWave 不复位 ghostInstant（避免撤盘帧闪），
      // 这里分组路径起波时复位：分组补间要 180ms 平滑，不能被 0s 吞掉。
      ghostInstant.value = false
    }
    nextTick(() => {
      if (waveOn.value && pending.value) iconMorphStarted.value = true
    })
    const started = Date.now()

    // 有圆盘副本（ghost）时分组整棵不翻：真页变量统一继承 applied，撤盘帧 commit 翻 applied、
    // 真页 instant 对齐目标色（见 ghostInstant）。分组路径（无 ghost）才逐分组 scheduleFlip。
    if (!ghostOn.value)
      for (const [id, g] of [...groups]) scheduleFlip(id, g, origin, knownScroll, r, started)

    // ghost 路径由原生 theme-wave 组件在 UI 线程推进半径（Worklet，失败时组件内定时器降级），
    // Vue/store 不再每 STEP_MS 写一次行内样式。无 ghost 的页面仍用原来的分组波浪步进。
    if (!ghostOn.value) {
      waveStep = setInterval(() => {
        const p = Math.min(1, (Date.now() - started) / WAVE_MS)
        waveRadius.value = r * p
        if (p >= 1) {
          if (waveStep !== null) {
            clearInterval(waveStep)
            waveStep = null
          }
          // 收尾把半径再放大一档，让 8px 软边也移出视口，此时视口内是实心的新主题底色
          waveRadius.value = r * 2
        }
      }, STEP_MS)
    }

    // 圆心按按下那一点的滚动量画在根容器上，缓存里的滚动量如果过期了会整圈错位，所以读准就校正
    readScrollY()
      .then((s) => {
        if (!waveOn.value || Math.abs(s - knownScroll) < 8) return
        knownScroll = s
        waveY.value = origin.y + s
        if (!ghostOn.value)
          for (const [id, g] of [...groups]) scheduleFlip(id, g, origin, s, r, started)
      })
      .catch(() => {})

    if (ghostOn.value) {
      ghostDoneTimer = setTimeout(finishGhostWave, WAVE_MS + 500)
    } else {
      waveTimers.push(
        setTimeout(() => {
          commit()
        }, WAVE_MS + COMMIT_LEAD)
      )
      waveTimers.push(setTimeout(clearWave, WAVE_MS + COMMIT_LEAD + COMMIT_TO_CLEAR))
    }
  }

  /** 视口滚动偏移：波浪画在根容器上，根容器坐标系比视口高出滚过的部分 */
  function readScrollY(): Promise<number> {
    return new Promise((resolve) => {
      uni
        .createSelectorQuery()
        .selectViewport()
        .scrollOffset((res) => resolve((res as { scrollTop?: number } | null)?.scrollTop ?? 0))
        .exec()
    })
  }

  watch(resolved, (next) => {
    if (!animate.value) applied.value = next
  })

  function persist(): void {
    try {
      uni.setStorageSync(MODE_KEY, mode.value)
      uni.setStorageSync(ANIMATE_KEY, animate.value)
    } catch {
      // 存储不可用时主题只在本次会话生效，不该打断交互
    }
  }

  /** App onLaunch 调用：读回选择并首次定色（这一次不播动画） */
  function restore(): void {
    try {
      const saved = uni.getStorageSync(MODE_KEY) as ThemeMode
      if (saved === 'light' || saved === 'dark') mode.value = saved
      const savedAnim = uni.getStorageSync(ANIMATE_KEY)
      if (savedAnim === true || savedAnim === false) animate.value = savedAnim
    } catch {
      // 读不到就用默认值
    }
    applied.value = resolved.value
  }

  function setMode(next: ThemeMode): void {
    mode.value = next
    persist()
  }

  /** 开关入口：按当前主题取反 */
  function toggle(): ThemeName {
    setMode(resolved.value === 'dark' ? 'light' : 'dark')
    return resolved.value
  }

  /** 圆盘盖满视口那一帧调用 */
  function commit(): void {
    // 翻色先落地、撤盘晚一帧：applied 翻转让真页 var(--d-bg-page) 瞬时跳到目标色（撤盘前被满盘盖着，
    // 跳变不可见），nextTick 再撤盘（ghostOn=false → display:none 裁掉满盘）。
    // 撤盘那一帧真页背景已是目标色，盘面消失时逐像素=真页，无缝。
    // theme-wave 撤盘时 stop() 不再归 0 progress，满盘被 display:none 直接隐藏，不会闪 0 尺寸空盘。
    applied.value = resolved.value
    nextTick(() => {
      ghostOn.value = false
    })
  }

  function finishGhostWave(): void {
    if (!ghostOn.value || !pending.value) return
    if (ghostDoneTimer !== null) {
      clearTimeout(ghostDoneTimer)
      ghostDoneTimer = null
    }
    // 撤盘(commit)与 clearWave 之间留 2 帧（COMMIT_TO_CLEAR=66ms）：
    // commit() 先翻 applied（真页被铺满的圆盘盖着，翻色不可见），nextTick 撤盘（ghostOn=false），
    // 再给一帧让撤盘渲染落地，然后才 clearWave() 把 ghostInstant/waveOn 复位 ——
    // 若同帧撤盘+清 wave，真页那一瞬承色还挂着 0s 补间（旧色），画面会闪一下旧底色。
    waveTimers.push(setTimeout(clearWave, COMMIT_TO_CLEAR))
    commit()
  }

  function setAnimate(next: boolean): void {
    animate.value = next
    persist()
  }

  return {
    mode,
    animate,
    applied,
    resolved,
    pending,
    tokens,
    varsStyle,
    groupVarsStyle,
    backgroundHex,
    cardHex,
    windowTextStyle,
    targetBackgroundHex,
    waveOn,
    iconMorphStarted,
    waveX,
    ghostCenterY,
    waveTargetRadius,
    waveDuration: WAVE_MS,
    viewport,
    rootStyle,
    ghostInstant,
    asset,
    targetAsset,
    ghostVisible,
    registerGhost,
    restore,
    setMode,
    setAnimate,
    toggle,
    commit,
    finishGhostWave,
    registerSweep,
    unregisterSweep,
    refreshSweep,
    sweepStyle,
    startWave,
    clearWave
  }
})

/**
 * 把本组件的某个节点登记成主题波的分组。
 *
 * 波浪期间页面根容器绑的是旧主题变量，各分组在自己的根节点上绑这里返回的 style：
 * 波扫到该分组时 store 把目标主题的变量串下发到它身上（自定义属性能往子树继承，spike S1b 实测），
 * 于是「扫过的区域已经是新主题」，而不是等整页一起跳色。
 *
 * 选择器查询止步于自定义组件标签，所以必须 `.in(实例)` 在组件自己作用域里量，且选择器要指到
 * 真正绑 style 的那个节点。矩形不在波浪上量（10 个分组并发要 420ms 以上，会把波锋冻住），
 * 登记时量一次、每波结束后再刷一次；`fixed` 告诉 store 该节点吸边还是随滚动移动。
 */
export function useThemeSweep(selector: string, fixed = false): ComputedRef<string> {
  const theme = useThemeStore()
  const inst = getCurrentInstance()
  const measure = (): Promise<Rect | null> =>
    new Promise((resolve) => {
      const query = inst
        ? uni.createSelectorQuery().in(inst.proxy as never)
        : uni.createSelectorQuery()
      query
        .select(selector)
        .boundingClientRect((res) => {
          const r = res as (UniApp.NodeInfo & { width?: number; height?: number }) | null
          if (!r || r.width === undefined || r.height === undefined) {
            resolve(null)
            return
          }
          resolve({ x: r.left ?? 0, y: r.top ?? 0, w: r.width, h: r.height })
        })
        .exec()
    })

  const id = theme.registerSweep(measure, fixed)
  // 登记在 setup 阶段，节点还没布局好，那一次多半量空；渲染完成再量一次，首波才有缓存可用
  nextTick(() => theme.refreshSweep(id))
  onScopeDispose(() => theme.unregisterSweep(id))

  return computed(() => theme.sweepStyle(id))
}

/**
 * 把本页登记为「备好了逐像素揭示副本」的页面 —— 只有登记过的页面起波时才走圆盘路径。
 *
 * 登记必须跟着**可见性**走，不能挂在挂载上：tab 页常驻不销毁，跳到详情/我的页之后首页仍在栈里，
 * 若按挂载登记，那些没有副本的页面起波时会读到 ghostLayers > 0 —— 分组不翻、渐变也不画，
 * 整页憋到波尾一次性跳色，比现在更差。谁在眼前谁负责画自己的副本。
 *
 * 页面用法：`useThemeGhost()` + 模板里按 `theme.ghostVisible` 挂副本，副本绑 `theme.groupVarsStyle`，
 * 外壳绑 `theme.ghostDiscStyle`、盒内偏移绑 `theme.ghostPageStyle`。
 */
export function useThemeGhost(): void {
  const theme = useThemeStore()
  let release: (() => void) | null = null
  onShow(() => {
    if (!release) release = theme.registerGhost()
  })
  onHide(() => {
    release?.()
    release = null
  })
  onScopeDispose(() => {
    release?.()
    release = null
  })
}
