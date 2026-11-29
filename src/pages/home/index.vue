<script setup lang="ts">
/**
 * 首页（技术方案 §8.8 / WBS T3.5）—— 只做编排，不做实现。
 *
 * 分工边界：骨架/空态/错误重试三态、下拉刷新、触底加载更多全部在 PlanList 内部（§4.7 已验收口径），
 * 页面一行都不重复写；倒计时心跳与 onShow/onHide 归 usePageRefresh（§7.3），切 tab 回来把列表归零
 * 归 useTabScrollReset —— 页面自己一行 onShow/onHide 都不写，也不挂任何定时器。
 */
import { nextTick, ref, watch } from 'vue'
import BaseNavbar from '@/components/base/BaseNavbar/index.vue'
import BaseTabBar from '@/components/base/BaseTabBar/index.vue'
import PlanCard from '@/components/business/PlanCard/index.vue'
import PlanList from '@/components/business/PlanList/index.vue'
import type { PlanListScrollEvent } from '@/components/business/PlanList/types'
import { fetchPlanList } from '@/api/plan'
import { usePageRefresh, useTabScrollReset, type PageFetcher } from '@/composables'
import { PlanStatus } from '@/constants/plan'
import { PAGE_KEYS } from '@/constants/pages'
import { usePlanStore } from '@/stores/plan'
import type { PageResult } from '@/types/api'
import type { PlanSummary } from '@/types/models'
import { logger } from '@/utils/logger'
import BaseThemeTransition from '@/components/base/BaseThemeTransition/index.vue'
import { useThemeStore, useThemeSweep, useThemeGhost } from '@/stores/theme'

const theme = useThemeStore()
// 主题波分组：发布浮层是页面里最大的一块实底色，波扫到底部才换
const sweepFab = useThemeSweep('.home__fab-bar', true)

/** 滚动切 FAB 的最小间隔：scroll 事件是逐帧的，不节流就是把 setData 打成刷屏（§11.1） */
const FAB_THROTTLE_MS = 120
/** 方向判定死区（px）：小于这个位移算手指抖动，不翻转 FAB 状态 */
const FAB_DEAD_ZONE = 4

const planStore = usePlanStore()
const planListRef = ref<InstanceType<typeof PlanList> | null>(null)

/**
 * api 的入参是 PageQuery 对象，PageFetcher 要的是 (cursor, pageSize)，两者形状不同 → 必须包一层。
 * 首页与我的页只差这一个函数（§10），组件不认识 api。
 */
const fetcher: PageFetcher<PlanSummary> = (cursor, pageSize) => fetchPlanList({ cursor, pageSize })

/**
 * 首屏缓存回填（§8.7「切 tab 不重查」）：口径在 store 里（homePage 决定「空桶算没加载过」），
 * 页面不再自己判 `list.length > 0` —— 我的页四个 filter 桶共用同一条规则，写两处就会分叉。
 */
function seed(): PageResult<PlanSummary> | null {
  return planStore.homePage()
}

/** 每页成功回吐给 store：列表态在组件里，跨页一致的状态在这里（§7.2） */
function onPage(page: PageResult<PlanSummary>, append: boolean): void {
  planStore.setHomePage(page, append)
}

/** 失败提示由 api 层统一 toast（§7.1，request.ts 非 silent 分支已弹），这里只留日志，绝不弹第二条 */
function onError(error: unknown): void {
  logger.warn('home', 'plan.list failed', error)
}

// —— FAB：滚动时节流收起/半透明（§8.8「不跟手」：T0 实测 SharedValue 无法经 Vue 模板承载，见兼容清单 §2.5）
const fabCollapsed = ref(false)
let lastScrollTop = 0
let lastToggleAt = 0

/* ———— 逐像素揭示圆盘（原型：只有首页备了副本，其余页仍走分组换色）———— */

/** 列表实时滚动量：圆盘挂上那一刻取一次快照，波期间副本不跟着滚（副本是静态的，跟着滚对不齐） */
const liveScrollTop = ref(0)
/** 副本要画的卡片：起波时从列表实例抄一份引用，波中途插入/删除不会把已画的位置挪动 */
const ghostItems = ref<PlanSummary[]>([])
const ghostTop = ref(0)
const waveRenderer = ref<'pending' | 'worklet' | 'fallback'>('pending')

useThemeGhost()

function onWaveRenderer(event: { detail?: { renderer?: 'worklet' | 'fallback' } }): void {
  waveRenderer.value = event.detail?.renderer ?? 'pending'
}

function onWaveDone(): void {
  theme.finishGhostWave()
}

// 「圆盘出现」= 起波首帧：副本与真实页同一帧挂载，开关形变也从同一时刻开始
watch(
  () => theme.ghostVisible,
  (on) => {
    if (!on) return
    ghostItems.value = [...(planListRef.value?.list ?? planStore.homePage()?.list ?? [])]
    ghostTop.value = liveScrollTop.value
  }
)

/**
 * 事件来自 PlanList 转发的内部 scroll-view（小程序原生事件不跨自定义组件边界，组件已显式 triggerEvent）。
 * scroll 是逐帧的，所以判定全部留在页面这一侧：组件只透传，不设第二套节流口径。
 */
function onListScroll(event: PlanListScrollEvent): void {
  const top = event.detail?.scrollTop ?? 0
  // 圆盘副本按挂载那一刻的滚动量摆位，这条必须每帧记全（下面的节流只管 FAB，不能顺带把它节掉）
  liveScrollTop.value = top
  const now = Date.now()
  const elapsed = now - lastToggleAt
  // elapsed < 0 说明用户改了本地时钟，按「到点」放行，不能让节流条件永远为假把 FAB 冻住
  if (elapsed >= 0 && elapsed < FAB_THROTTLE_MS) return

  const delta = top - lastScrollTop
  if (delta > -FAB_DEAD_ZONE && delta < FAB_DEAD_ZONE) return

  lastToggleAt = now
  lastScrollTop = top
  // 向下滚（正文优先）收起，向上滚或已回到顶部恢复
  fabCollapsed.value = top > 0 && delta > 0
}

/** 圆盘期间这层盾只吃掉一下：波走完 0.85s，这段时间不该再滚走或点开真列表 */
function onGhostShield(): void {
  /* 空实现：绑定本身就是目的 */
}

function onPublish(): void {
  // T4.11 才做真编辑器，当前是占位页；路由已在 pages.json 注册
  uni.navigateTo({ url: '/pages/plan/edit/index' })
}

function onCardClick(planId: string, openContainer?: unknown): void {
  // query 参数名固定为 planId；openContainer 为卡片 open-container 的实例（Skyline 容器转场动画），
  // 拿不到时（查询失败 / 基础库 < 3.12.2）走普通跳转，不报错
  const options = {
    url: `/pages/plan/detail/index?planId=${planId}`
  } as Parameters<typeof uni.navigateTo>[0] & { withOpenContainer?: unknown }
  if (openContainer) options.withOpenContainer = openContainer
  uni.navigateTo(options)
}

/**
 * 倒计时归零：只把状态写进 store，让其他消费方（我的页 / 统计）看到一致口径。
 * 卡片自身置灰由 PlanCard 的 expired 负责，这里不整表刷新、不重新请求（§8.5「视觉归前端、真状态归云端」）。
 * 长按不接：首页没有管理入口，那是我的页 T5.6 的职责。
 */
function onExpire(planId: string): void {
  planStore.patchPlan(planId, { status: PlanStatus.Ended })
}

/**
 * 首屏加载与差异化刷新都挂在 onRefresh 上（§7.3）：
 * usePageRefresh 已经接管 onShow/onHide 的 resumeTick/pauseTick、60s 新鲜度判定和跨页失效（invalidatePage），
 * 页面不写 onShow/onHide，也不自己数时间。nextTick 兜住「首次 onShow 早于子组件挂载」这一帧。
 *
 * force 用 usePageRefresh 递过来的 first，这是 seed 与 invalidatePage 的交界处：
 * - 首次加载 → 非 force，seed 命中缓存就不发请求（§8.7 冷启动/切回来秒出）；
 * - 非首次 → 这次进到这里只可能是数据过期或被跨页失效（发布/编辑/删除后回来），必须绕过 seed 真请求，
 *   否则 invalidatePage('home') 会被缓存吞掉，新发的计划要等用户手拽下拉刷新才出现。
 *   不用组件的 `loaded` 代替 first：那是**实例级**状态，一个列表实例服务多个数据桶时（我的页四个 filter）分不清桶。
 */
usePageRefresh({
  key: PAGE_KEYS.home,
  onRefresh: async ({ first }) => {
    await nextTick()
    const list = planListRef.value
    // 组件实例还没挂上（首帧竞态）→ 抛给 usePageRefresh 的 catch：它不盖新鲜度戳，下次 onShow 会自动重试，
    // 而不是把页面永久停在骨架屏上。这条分支正常情况下不应该命中。
    if (!list) throw new Error('planList instance not mounted')
    await list.reload({ force: !first })
  }
})

// 切 tab 回到本页 → 列表回到顶部（用户 2026-11-18 口径）。从详情页返回那一次不动位置，
// 区分两种 onShow 的口径在 composable 里，这里只管「归零归谁」。
useTabScrollReset(() => {
  planListRef.value?.scrollToTop()
})
</script>

<template>
  <page-meta
    :background-color="theme.backgroundHex"
    :background-text-style="theme.windowTextStyle"
  />
  <view class="home" :class="{ 'home--instant': theme.ghostInstant }" :style="theme.rootStyle">
    <BaseNavbar class="home__nav" title="点子商量局" :backable="false" :theme-toggle="false" />

    <PlanList
      ref="planListRef"
      class="home__list"
      :fetcher="fetcher"
      :seed="seed"
      :on-page="onPage"
      :on-error="onError"
      :float-clearance="true"
      :inner-top-gap="true"
      empty-text="还没有计划，点下方发布第一条"
      @click="onCardClick"
      @expire="onExpire"
      @scroll="onListScroll"
    />

    <!-- 发布按钮与我的页退出登录同款：底部居中透明浮层 + 白底 pill，列表从四周透出 -->
    <view class="home__fab-bar" :style="sweepFab">
      <view
        :class="[
          fabCollapsed ? 'home__fab home__fab--collapsed' : 'home__fab',
          { 'home__fab--instant': theme.ghostInstant }
        ]"
        hover-class="home__fab--hover"
        @tap="onPublish"
      >
        <text class="home__fab-plus">+</text>
        <text class="home__fab-text">发布</text>
      </view>
    </view>

    <!-- 底部导航：fixed 悬浮，不占这一列的空间；滚动到底的让位由 PlanList 在内容尾部垫（float-clearance） -->
    <BaseTabBar active="home" />

    <!--
      逐像素揭示圆盘：第二份实时渲染绑目标主题变量，原生 theme-wave 组件用 Worklet 在 UI 线程
      推进圆形裁剪与盒内偏移；Worklet 不可用时由同一组件降级到 33ms 定时器，Vue/store 不参与逐帧更新。
    -->
    <theme-wave
      class="home__ghost"
      :active="theme.ghostVisible"
      :x="theme.waveX"
      :y="theme.ghostCenterY"
      :radius="theme.waveTargetRadius"
      :duration="theme.waveDuration"
      :viewport-width="theme.viewport.w"
      :viewport-height="theme.viewport.h"
      :data-renderer="waveRenderer"
      @renderer="onWaveRenderer"
      @done="onWaveDone"
    >
      <view v-if="theme.ghostVisible" class="home__ghost-page" :style="theme.groupVarsStyle">
        <BaseNavbar
          class="home__ghost-nav"
          title="点子商量局"
          :backable="false"
          :theme-toggle="false"
          preview
        />
        <view class="home__ghost-list">
          <view class="home__ghost-flow" :style="`transform: translateY(-${ghostTop}px)`">
            <view class="home__ghost-gap" />
            <view v-for="item in ghostItems" :key="item.planId" class="home__ghost-item">
              <PlanCard :summary="item" :animated="false" ghost />
            </view>
          </view>
        </view>
        <view class="home__ghost-bar">
          <!-- 发布 pill 连当前收起状态一起抄：盘里盘外同一帧必须长得一样 -->
          <view :class="fabCollapsed ? 'home__fab home__fab--collapsed' : 'home__fab'">
            <text class="home__fab-plus">+</text>
            <text class="home__fab-text">发布</text>
          </view>
        </view>
        <BaseTabBar class="home__ghost-tabbar" active="home" :pinned="false" :preview="true" />
      </view>
    </theme-wave>
    <!-- 波期间把整页交互按住：真列表被滚走就和盘里那份对不上了（小程序没有 pointer-events，只能盖一层） -->
    <view v-if="theme.ghostVisible" class="home__ghost-shield" @tap="onGhostShield" />

    <BaseThemeTransition :show-toggle="true" />
  </view>
</template>

<style lang="scss" scoped>
// 根节点必须 flex 纵向 + overflow hidden，否则 PlanList 的 flex: 1 拿不到高度（组件 README 同条）
.home {
  @include page-root;
  background-color: $color-bg-page;
}

.home__nav {
  // 组件宿主节点（`<base-navbar>` 这个标签本身）在页面 flex 列里，不参与伸缩
  flex-shrink: 0;
}

// 组件宿主节点的兜底：小程序里自定义组件是一个真实节点，`.plan-list` 的 flex: 1 是相对它算的。
// 这里把宿主节点也做成「撑满剩余空间 + flex 列」，页面根 → 宿主 → scroll-view 三段才连得上高度；
// 若运行时组件是虚节点（virtualHost），这几条落在不存在的节点上，无副作用。
.home__list {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

// 发布浮层与我的页退出登录同口径（#62）：fixed 底部居中透明带 + 白底 pill，列表从四周透出。
// fixed 是 T0 实测可用项（兼容清单 §2.2），故浮层是 scroll-view 的兄弟节点而不是子节点。
// 置底改为让位给悬浮胶囊（above-tabbar），胶囊占掉的那条带 + 安全区不能再压一次浮层。
// $space-3 而不是 $space-2：胶囊为容纳加厚的色块内衬长到 124rpx，带高多了 12rpx，
// 间距不跟着抬就会贴到胶囊沿上。
.home__fab-bar {
  position: fixed;
  left: 0;
  right: 0;
  @include flex-center;
  @include above-tabbar($space-3);
}

.home__fab {
  @include theme-wave;
  @include flex-center;
  min-height: $tap-min-height;
  padding: 0 $space-5;
  background-color: $color-bg-card;
  border-radius: $radius-round;
  box-shadow: $shadow-popup;
  // 动效只走 CSS transition（兼容清单 §2.5：worklet 跟手在本工程不可用）；
  // opacity/transform 并入 theme-wave 的属性列表，简写不能单独再写（会盖掉 theme-wave 那 4 条）
  transition-property: background-color, color, border-color, opacity, transform;
  transition-duration:
    $duration-wave-blend, $duration-wave-blend, $duration-wave-blend, $duration-base, $duration-base;
  transition-timing-function: linear linear linear ease ease;
}

.home__fab--collapsed {
  opacity: 0.5;
  transform: scale(0.85);
}

// ghost 撤盘帧 instant 对齐：撤盘瞬间真页发布 pill 底色/边框=盘内目标色，不露 180ms 补间旧色；
// 只关承色三项，opacity/transform（收起缩放）动画保留——那是滚动收起的交互，不该被主题撤盘吞掉。
.home__fab--instant {
  transition-property: background-color, color, border-color;
  transition-duration: 0s;
  transition-timing-function: linear;
}

.home__fab--hover {
  opacity: 0.85;
}

.home__fab-plus {
  margin-right: $space-1;
  font-size: $font-lg;
  font-weight: $font-weight-medium;
  line-height: $line-tight;
  color: $color-primary-text;
}

.home__fab-text {
  font-size: $font-md;
  font-weight: $font-weight-medium;
  color: $color-primary-text;
}

/* ——————————————————————— 逐像素揭示圆盘（原型）———————————————————————
   层序走文档顺序（后写的盖先写的，兼容清单里的口径），不引入 z-index。
   副本的尺寸全部照抄真页面那几条：容器圆角/内缩、卡间 $card-gap、pill 与胶囊的置底偏移，
   差一个数就是盘里盘外错一位，比不切换还显眼。 */

// 外壳的定位与裁剪由原生 theme-wave 组件下发；这里只保留类名供 automator 定位。
.home__ghost-page {
  position: absolute;
  left: 0;
  top: 0;
  width: 100%;
  height: 100%;
  @include page-root;
  background-color: $color-bg-page;
}

.home__ghost-nav {
  flex-shrink: 0;
}

// 与 .plan-list + .plan-list--flush-top 同口径：容器圆角裁切进出上下沿的卡
.home__ghost-list {
  flex: 1;
  min-height: 0;
  margin: 0 $space-3;
  width: calc(100% - #{$space-3 * 2});
  border-radius: $radius-lg;
  overflow: hidden;
}

// 被滚动量整体上移的那一段（inline transform 取自挂载时的 liveScrollTop 快照）。
// 位移只写在这一层：靠改容器高度模拟滚动会把下方 pill 一起顶走。
.home__ghost-flow {
  min-height: 0;
}

// 首卡上沿的留白：与 .plan-list__top 同值，否则副本整列比真页面低一格
.home__ghost-gap {
  height: $card-gap;
}

.home__ghost-item {
  padding: 0 0 $card-gap;
}

// 发布 pill 的置底带：与 .home__fab-bar 同算式，只是参照从视口换成副本那个视口盒
.home__ghost-bar {
  position: absolute;
  left: 0;
  right: 0;
  @include flex-center;
  @include above-tabbar($space-3);
}

// 兜住宿主节点：BaseTabBar 传 pinned=false 后自己是 absolute，参照就是这个盒
.home__ghost-tabbar {
  display: block;
}

// 波期间的整页交互闸门：透明、铺满、吃掉这 0.85s 里的滚动与点击
.home__ghost-shield {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
}
</style>

<!--
  撤盘帧整页 instant（根治「已结束卡先亮后灰」）。

  撤盘帧由 theme store 的 rootStyle 在 .home 根下发 --d-wave-twd: 0s，@theme-wave 的
  transition-duration 读此变量，子树所有承色节点（含已结束卡芯片/卡片/进度条）一并 0s 补间，
  逐像素对齐圆盘副本目标色。
  不用 `.a *` 通配（Skyline 下 `*` 选择器失效，实测压不住已结束卡），也不用「逐节点列
  --instant」（列漏任一承色节点就闪）。CSS 变量按子树继承，任何新承色节点只要挂 @theme-wave
  就自动吃 0s，不再需要枚举。
-->
