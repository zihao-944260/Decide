<script setup lang="ts">
import { computed } from 'vue'
import { VoteType } from '@/constants/plan'
import type { PlanOption } from '@/types/models'
import { compactCount, ratioPercent, textWidth } from '@/utils/format'
import { useThemeStore } from '@/stores/theme'
import type { Props } from './types'

const theme = useThemeStore()

const props = withDefaults(defineProps<Props>(), {
  showCount: true,
  animated: true,
  size: 'md',
  emptyText: '暂无人表态',
  options: () => [],
  myOption: ''
})

/** 云端计数字段可能是 undefined / NaN，这里一次性钳成非负整数，杜绝 NaN% 与负宽度 */
function safeCount(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 0
  return Math.floor(value)
}

const agree = computed(() => safeCount(props.votes.agree))
const disagree = computed(() => safeCount(props.votes.disagree))
const total = computed(() => agree.value + disagree.value)

/** 0 票是空态而不是 0%:0% 的假比例（§12 T3.2 验收标准） */
const isEmpty = computed(() => total.value <= 0)

/**
 * 占比钳位统一走 utils/format 的 ratioPercent（part/whole → 0~1，whole<=0 给 0），
 * 本地不再写第二份 clamp；0 票由上面的 isEmpty 走空态，不会走到这里。
 */
const agreePercent = computed(() => {
  if (isEmpty.value) return 0
  return Math.round(ratioPercent(agree.value, total.value) * 100)
})
// 反向用 100 减：两边四舍五入后必然铺满整条，不会出现 33% + 66% = 99% 的缝隙
const disagreePercent = computed(() => (isEmpty.value ? 0 : 100 - agreePercent.value))

const agreeStyle = computed(() => `width: ${agreePercent.value}%`)
const disagreeStyle = computed(() => `width: ${disagreePercent.value}%`)

const isMyAgree = computed(() => props.myVote === VoteType.Agree)
const isMyDisagree = computed(() => props.myVote === VoteType.Disagree)

const agreeNameClass = computed(() =>
  isMyAgree.value ? 'vote-ratio-bar__name vote-ratio-bar__name--mine' : 'vote-ratio-bar__name'
)
const disagreeNameClass = computed(() =>
  isMyDisagree.value ? 'vote-ratio-bar__name vote-ratio-bar__name--mine' : 'vote-ratio-bar__name'
)

const segClass = computed(() =>
  props.animated ? 'vote-ratio-bar__seg' : 'vote-ratio-bar__seg vote-ratio-bar__seg--static'
)

const rootClass = computed(() => [
  'vote-ratio-bar',
  `vote-ratio-bar--${props.size}`,
  { 'vote-ratio-bar--instant': theme.ghostInstant }
])
// 条高写在 track 自己身上（Skyline 禁后代选择器，不能靠父级 size 类往下压）
const trackClass = computed(() => {
  const classes = ['vote-ratio-bar__track', `vote-ratio-bar__track--${props.size}`]
  if (isEmpty.value) classes.push('vote-ratio-bar__track--empty')
  return classes
})

const agreeCountText = computed(() => `${compactCount(agree.value)}人`)
const disagreeCountText = computed(() => `${compactCount(disagree.value)}人`)

/** 与 OptionCardList 同一道闸门：>= 2 个选项才是选项表决（#61），否则保持赞同/反对双色条 */
const MIN_OPTIONS = 2
const optionMode = computed(() => props.options.length >= MIN_OPTIONS)
const optionTotal = computed(() =>
  props.options.reduce((sum, option) => sum + safeCount(option.count), 0)
)
const optionEmpty = computed(() => optionTotal.value <= 0)
const showEmpty = computed(() => (optionMode.value ? optionEmpty.value : isEmpty.value))

interface OptionRow {
  id: string
  name: string
  percent: number
  countText: string
  nameClass: string
  trackClass: string
  fillClass: string
  fillStyle: string
  percentClass: string
  percentStyle: string
  countStyle: string
}

/**
 * 列宽 = 这一组里最长文案的格数 × CELL_PAD。格数用 textWidth（ASCII 0.5、CJK 1），
 * 「100%」记 2.0 格、「1人」记 1.5 格。
 *
 * 余量不能按墨迹算：iPhone 17 实测「100%」墨迹 2.3em（50.5rpx / 22rpx 字号），
 * 但排版还要吃字形边距，1.15（= 2.3em）时「100%」和人数直接贴成「100%1人」。
 * 1.30 → 2.6em 留出 6.7rpx，是既不折行也不贴字的最紧一档。
 */
const CELL_PAD = 1.3
const cellWidth = (text: string): string => `width: ${(textWidth(text) * CELL_PAD).toFixed(2)}em`
const widest = (texts: string[]): string =>
  texts.reduce((max, t) => (textWidth(t) > textWidth(max) ? t : max), texts[0])

/**
 * 每选项一行的视图模型：类名在这里拼好，模板每个节点只挂自己那份平铺 class
 * （Skyline 禁后代选择器，高亮不能靠父行 --mine 往下压）。
 *
 * 名称、占比、人数三列定宽，轨道 flex: 1 才会每行等宽 —— 否则轨道宽 = 行宽 − 内容宽，
 * 「八戒」那行就比「劳改猴」那行长出一截。定宽按「这一组里最长的那条文案」算（em），
 * 既保证等宽，又不会像按最坏形态写死那样常年空着一截，进度条能拿到更多行宽。
 */
const optionRows = computed<OptionRow[]>(() => {
  if (!optionMode.value || optionEmpty.value) return []
  const whole = optionTotal.value
  const cells = props.options.map((option: PlanOption) => {
    const count = safeCount(option.count)
    const percent = Math.round(ratioPercent(count, whole) * 100)
    return {
      option,
      percent,
      percentText: `${percent}%`,
      countText: `${compactCount(count)}人`
    }
  })
  const pctWidth = cellWidth(widest(cells.map((row) => row.percentText)))
  const countWidth = cellWidth(widest(cells.map((row) => row.countText)))
  return cells.map(({ option, percent, countText }) => {
    const mine = option.id === props.myOption
    const fillNames = ['vote-ratio-bar__option-fill']
    const nameNames = ['vote-ratio-bar__option-name']
    const percentNames = ['vote-ratio-bar__option-percent']
    if (mine) {
      fillNames.push('vote-ratio-bar__option-fill--mine')
      nameNames.push('vote-ratio-bar__option-name--mine')
      percentNames.push('vote-ratio-bar__option-percent--mine')
    }
    if (!props.animated) fillNames.push('vote-ratio-bar__option-fill--static')
    return {
      id: option.id,
      name: option.name,
      percent,
      countText,
      nameClass: nameNames.join(' '),
      trackClass: `vote-ratio-bar__option-track vote-ratio-bar__option-track--${props.size}`,
      fillClass: fillNames.join(' '),
      fillStyle: `width: ${percent}%`,
      percentClass: percentNames.join(' '),
      percentStyle: pctWidth,
      countStyle: countWidth
    }
  })
})
</script>

<template>
  <view :class="rootClass">
    <view v-if="optionMode && !optionEmpty" class="vote-ratio-bar__options">
      <view v-for="row in optionRows" :key="row.id" class="vote-ratio-bar__option">
        <text :class="row.nameClass">{{ row.name }}</text>
        <view :class="row.trackClass">
          <view :class="row.fillClass" :style="row.fillStyle" />
        </view>
        <text :class="row.percentClass" :style="row.percentStyle">{{ row.percent }}%</text>
        <text v-if="showCount" class="vote-ratio-bar__option-count" :style="row.countStyle">{{
          row.countText
        }}</text>
      </view>
    </view>

    <view v-if="!optionMode" :class="trackClass">
      <view
        v-if="!isEmpty"
        class="vote-ratio-bar__seg--agree"
        :class="segClass"
        :style="agreeStyle"
      />
      <view
        v-if="!isEmpty"
        class="vote-ratio-bar__seg--disagree"
        :class="segClass"
        :style="disagreeStyle"
      />
    </view>

    <view v-if="!optionMode && !isEmpty" class="vote-ratio-bar__labels">
      <view class="vote-ratio-bar__group">
        <view v-if="isMyAgree" class="vote-ratio-bar__mark vote-ratio-bar__mark--agree" />
        <text :class="agreeNameClass">赞同</text>
        <text class="vote-ratio-bar__percent vote-ratio-bar__percent--agree"
          >{{ agreePercent }}%</text
        >
        <text v-if="showCount" class="vote-ratio-bar__count">{{ agreeCountText }}</text>
      </view>
      <view class="vote-ratio-bar__group">
        <view v-if="isMyDisagree" class="vote-ratio-bar__mark vote-ratio-bar__mark--disagree" />
        <text :class="disagreeNameClass">反对</text>
        <text class="vote-ratio-bar__percent vote-ratio-bar__percent--disagree"
          >{{ disagreePercent }}%</text
        >
        <text v-if="showCount" class="vote-ratio-bar__count">{{ disagreeCountText }}</text>
      </view>
    </view>

    <text v-if="showEmpty" class="vote-ratio-bar__empty">{{ emptyText }}</text>
  </view>
</template>

<style lang="scss" scoped>
.vote-ratio-bar {
  @include flex-column;
  width: 100%;
}

// ghost 撤盘帧 instant 对齐：撤盘瞬间真页进度条=盘内目标色，不露 180ms 补间旧色。
// 只关承色三项；width（进度动画）不动——那是数据变化的动画，与主题撤盘无关。
.vote-ratio-bar--instant .vote-ratio-bar__track,
.vote-ratio-bar--instant .vote-ratio-bar__track--empty,
.vote-ratio-bar--instant .vote-ratio-bar__seg,
.vote-ratio-bar--instant .vote-ratio-bar__seg--static,
.vote-ratio-bar--instant .vote-ratio-bar__mark,
.vote-ratio-bar--instant .vote-ratio-bar__name,
.vote-ratio-bar--instant .vote-ratio-bar__count,
.vote-ratio-bar--instant .vote-ratio-bar__empty,
.vote-ratio-bar--instant .vote-ratio-bar__option-track,
.vote-ratio-bar--instant .vote-ratio-bar__option-name,
.vote-ratio-bar--instant .vote-ratio-bar__option-fill,
.vote-ratio-bar--instant .vote-ratio-bar__option-fill--static,
.vote-ratio-bar--instant .vote-ratio-bar__option-percent,
.vote-ratio-bar--instant .vote-ratio-bar__option-count {
  transition-property: background-color, color, border-color;
  transition-duration: 0s;
  transition-timing-function: linear;
}

.vote-ratio-bar__track {
  @include theme-wave;
  display: flex;
  flex-direction: row;
  width: 100%;
  overflow: hidden;
  background-color: $color-fill;
  border-radius: $radius-round;
}

.vote-ratio-bar__track--empty {
  @include theme-wave;
  background-color: $color-fill-deep;
}

.vote-ratio-bar__seg {
  height: 100%;
  // width 是进度条动画（$duration-base ease），theme-wave 三项走 180ms 线性；合并成一条 transition
  transition:
    width $duration-base ease-out,
    background-color $duration-wave-blend linear,
    color $duration-wave-blend linear,
    border-color $duration-wave-blend linear;
}

// animated=false：同类名后置覆盖 width 动画（保留 theme-wave 的底色渐变，只把 width 归 none 不可，整条简化）
.vote-ratio-bar__seg--static {
  transition:
    background-color $duration-wave-blend linear,
    color $duration-wave-blend linear,
    border-color $duration-wave-blend linear;
}

.vote-ratio-bar__seg--agree {
  background-color: $color-agree;
}

.vote-ratio-bar__seg--disagree {
  background-color: $color-disagree;
}

.vote-ratio-bar__labels {
  @include flex-between;
  margin-top: $space-1;
}

.vote-ratio-bar__group {
  display: flex;
  flex-direction: row;
  align-items: center;
  overflow: hidden;
}

// 我的票标记：真实节点小方块（Skyline 无伪元素）
.vote-ratio-bar__mark {
  @include theme-wave;
  flex-shrink: 0;
  width: $space-1;
  height: $space-1;
  margin-right: $space-1;
  border-radius: $radius-sm;
}

.vote-ratio-bar__mark--agree {
  background-color: $color-agree;
}

.vote-ratio-bar__mark--disagree {
  background-color: $color-disagree;
}

.vote-ratio-bar__name {
  @include theme-wave;
  flex-shrink: 0;
  margin-right: $space-1;
  color: $color-text-2;
}

.vote-ratio-bar__name--mine {
  color: $color-text-1;
  font-weight: $font-weight-semibold;
}

.vote-ratio-bar__percent {
  flex-shrink: 0;
}

.vote-ratio-bar__percent--agree {
  color: $color-agree-text;
}

.vote-ratio-bar__percent--disagree {
  color: $color-disagree-text;
}

.vote-ratio-bar__count {
  @include theme-wave;
  flex-shrink: 0;
  margin-left: $space-1;
  color: $color-text-3;
}

.vote-ratio-bar__empty {
  @include theme-wave;
  margin-top: $space-1;
  color: $color-text-3;
  text-align: center;
}

// 条高走比例条专用 token（tokens.scss），不借间距 token
.vote-ratio-bar--sm {
  font-size: $font-xs;
}

.vote-ratio-bar--md {
  font-size: $font-sm;
}

.vote-ratio-bar--lg {
  font-size: $font-md;
}

.vote-ratio-bar__track--sm {
  height: $ratio-bar-sm;
}

.vote-ratio-bar__track--md {
  height: $ratio-bar-md;
}

.vote-ratio-bar__track--lg {
  height: $ratio-bar-lg;
}

.vote-ratio-bar__options {
  @include flex-column;
  width: 100%;
}

// Skyline 下 margin 不折叠，行间距只给一侧
.vote-ratio-bar__option {
  display: flex;
  flex-direction: row;
  align-items: center;
  width: 100%;
  margin-bottom: $space-1;
}

// 三列定宽，轨道 flex: 1 才能每行等宽。文字固定 $font-xs（不跟 size 走：size 只管条高，
// 详情页 30rpx 的正文号会把三列一起撑宽），列宽一律用 em 表达：CJK 字宽 = 1em，
// 格数就是字数，字号一变列宽自动跟着收。
// 名称列 3 字（上限 20 字，超出单行 ellipsis）；占比 / 人数两列由脚本按最长文案算格数。
.vote-ratio-bar__option-name {
  @include ellipsis-1;
  @include theme-wave;
  flex-shrink: 0;
  width: 3em;
  margin-right: $space-2;
  font-size: $font-xs;
  color: $color-text-2;
}

.vote-ratio-bar__option-name--mine {
  color: $color-primary-text;
  font-weight: $font-weight-semibold;
}

.vote-ratio-bar__option-track {
  @include theme-wave;
  flex: 1;
  min-width: 0;
  overflow: hidden;
  background-color: $color-fill;
  border-radius: $radius-round;
}

.vote-ratio-bar__option-track--sm {
  height: $ratio-bar-sm;
}

.vote-ratio-bar__option-track--md {
  height: $ratio-bar-md;
}

.vote-ratio-bar__option-track--lg {
  height: $ratio-bar-lg;
}

.vote-ratio-bar__option-fill {
  height: 100%;
  background-color: $color-fill-deep;
  border-radius: $radius-round;
  // width 进度动画 + 底色/文字 theme-wave 渐变，合并成一条
  transition:
    width $duration-base ease-out,
    background-color $duration-wave-blend linear,
    color $duration-wave-blend linear,
    border-color $duration-wave-blend linear;
}

.vote-ratio-bar__option-fill--mine {
  background-color: $color-primary;
}

.vote-ratio-bar__option-fill--static {
  transition:
    background-color $duration-wave-blend linear,
    color $duration-wave-blend linear,
    border-color $duration-wave-blend linear;
}

// 占比列左对齐：数字贴着进度条起笔，右对齐会把这段间距让给列框余量，读起来就是「右侧空一大块」。
// 宽度来自行内 style（脚本算的 em 格数）
.vote-ratio-bar__option-percent {
  @include theme-wave;
  flex-shrink: 0;
  margin-left: $space-2;
  font-size: $font-xs;
  color: $color-text-3;
  white-space: nowrap;
}

.vote-ratio-bar__option-percent--mine {
  color: $color-primary-text;
  font-weight: $font-weight-semibold;
}

// 人数列宽度同样来自行内 style；nowrap 保证极端文案也不会把「人」折到第二行
.vote-ratio-bar__option-count {
  @include theme-wave;
  flex-shrink: 0;
  margin-left: $space-1;
  font-size: $font-xs;
  color: $color-text-3;
  white-space: nowrap;
}
</style>
