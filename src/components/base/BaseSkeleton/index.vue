<script setup lang="ts">
import { computed } from 'vue'
import type { Props } from './types'

const props = withDefaults(defineProps<Props>(), {
  rows: 3,
  avatar: false,
  title: false,
  type: 'card',
  count: 3,
  animated: true
})

// 骨架只画形状不画内容，占位元素用长度数组驱动 v-for
function build(len: number): number[] {
  return Array.from({ length: len }, (_unused, index) => index + 1)
}

/** 配图三宫格：与详情页 `Limit.IMAGE_MAX` 的展示上限同格数，格子等宽 */
const GALLERY_TILES = 3

// card 叠 count 张仿 PlanCard 的整卡（#64：单张小骨架与真列表观感差太远，列表首屏给 5 张铺出底边半行）；list/comment/detail 同用 count
const groupCount = computed(() => Math.max(1, props.count))
const groups = computed(() => build(groupCount.value))
const rowList = computed(() => build(Math.max(1, props.rows)))
const tiles = computed(() => build(GALLERY_TILES))
const barClass = computed(() => ({ 'base-skeleton__bar--animated': props.animated }))

// 错峰：相邻组扫光相位错开 400ms，四档轮转（card 五张 → 0/400/800/1200/0；detail 四卡 → 0/400/800/1200，
// 扫光沿页面向下流动；1600ms 一圈正好被 4×400 整除，不断档）
const SWEEP_LAG_MS = 400

/** 扫光延迟：组序号从 1 起，四档轮转 */
function lagStyle(group: number): string {
  return `animation-delay: ${((group - 1) % 4) * SWEEP_LAG_MS}ms`
}

/**
 * 行修饰：末行缩短打破等宽节奏，首行是否吃掉上间距看它上面有没有别的块。
 * flex 下 margin 不折叠，所以「谁提供间距」必须唯一。
 */
function rowMod(index: number, tightFirst: boolean): Record<string, boolean> {
  return {
    'base-skeleton__row--short': index === rowList.value.length - 1,
    'base-skeleton__row--tight': index === 0 && tightFirst
  }
}
</script>

<template>
  <view class="base-skeleton">
    <!--
      detail：仿计划详情页的四张卡（作者/标题/正文 → 配图 → 表决 → 评论），
      每张卡自带 card 内衬与 $card-gap 上间距，页面只给左右留白，替换成真内容时不跳版。
    -->
    <template v-if="type === 'detail'">
      <!-- 第一卡：作者行（头像 + 昵称 + 倒计时胶囊）→ 细分割线 → 大标题 → 正文 -->
      <view class="base-skeleton__block">
        <view class="base-skeleton__head">
          <view class="base-skeleton__author">
            <view class="base-skeleton__avatar" :class="barClass" />
            <view class="base-skeleton__nick" :class="barClass" />
          </view>
          <view class="base-skeleton__chip base-skeleton__chip--lg" :class="barClass" />
        </view>
        <view class="base-skeleton__hairline" />
        <view class="base-skeleton__title-xl" :class="barClass" />
        <view class="base-skeleton__body">
          <view
            v-for="(row, rowIndex) in rowList"
            :key="row"
            class="base-skeleton__row"
            :class="[barClass, rowMod(rowIndex, true)]"
          />
        </view>
        <view v-if="animated" class="base-skeleton__shimmer" :style="lagStyle(1)" />
      </view>

      <!-- 配图卡：三格并排、正方形，边距与详情页 gallery 同源 -->
      <view class="base-skeleton__block">
        <view class="base-skeleton__gallery">
          <view v-for="tile in tiles" :key="tile" class="base-skeleton__gallery-item">
            <view class="base-skeleton__gallery-tile" :class="barClass" />
          </view>
        </view>
        <view v-if="animated" class="base-skeleton__shimmer" :style="lagStyle(2)" />
      </view>

      <!-- 表决卡：区块标题 → 大号比例条 + 左右图例 → 赞同/反对两颗按钮 -->
      <view class="base-skeleton__block">
        <view class="base-skeleton__section-head">
          <view class="base-skeleton__section-title" :class="barClass" />
        </view>
        <view class="base-skeleton__ratio base-skeleton__ratio--lg" :class="barClass" />
        <view class="base-skeleton__labels">
          <view class="base-skeleton__label base-skeleton__label--lg" :class="barClass" />
          <view
            class="base-skeleton__label base-skeleton__label--lg base-skeleton__label--short"
            :class="barClass"
          />
        </view>
        <view class="base-skeleton__actions">
          <view class="base-skeleton__action-cell">
            <view class="base-skeleton__action" :class="barClass" />
          </view>
          <view class="base-skeleton__action-cell">
            <view class="base-skeleton__action" :class="barClass" />
          </view>
        </view>
        <view v-if="animated" class="base-skeleton__shimmer" :style="lagStyle(3)" />
      </view>

      <!-- 评论卡：区块标题 + 条数 → count 条评论项（头像 + 昵称/时间 + 内容行） -->
      <view class="base-skeleton__block">
        <view class="base-skeleton__section-head">
          <view class="base-skeleton__section-title" :class="barClass" />
          <view class="base-skeleton__section-count" :class="barClass" />
        </view>
        <view
          v-for="group in groups"
          :key="group"
          class="base-skeleton__comment"
          :class="{ 'base-skeleton__comment--first': group === 1 }"
        >
          <view class="base-skeleton__avatar" :class="barClass" />
          <view class="base-skeleton__lines">
            <view class="base-skeleton__comment-head">
              <view class="base-skeleton__nickbar" :class="barClass" />
              <view class="base-skeleton__timebar" :class="barClass" />
            </view>
            <view class="base-skeleton__crow" :class="barClass" />
          </view>
        </view>
        <view v-if="animated" class="base-skeleton__shimmer" :style="lagStyle(4)" />
      </view>
    </template>

    <template v-else>
      <view
        v-for="group in groups"
        :key="group"
        class="base-skeleton__group"
        :class="{ 'base-skeleton__group--gap': type === 'card' && group > 1 }"
      >
        <!-- card：仿 PlanCard 的整卡（#64），元素做中度合并——作者行/标题/摘要/比例条/一条底栏元信息，
             外加真实节点的扫光带（白底上不可见、扫过灰条提亮；兼容清单 §2.2 实测组合，不用伪元素） -->
        <view v-if="type === 'card'" class="base-skeleton__card">
          <view class="base-skeleton__head">
            <view class="base-skeleton__author">
              <view class="base-skeleton__avatar base-skeleton__avatar--tight" :class="barClass" />
              <view class="base-skeleton__nick" :class="barClass" />
            </view>
            <view class="base-skeleton__chip" :class="barClass" />
          </view>
          <view class="base-skeleton__titlebar" :class="barClass" />
          <view class="base-skeleton__descbar" :class="barClass" />
          <view class="base-skeleton__ratio" :class="barClass" />
          <view class="base-skeleton__foot">
            <view class="base-skeleton__stat" :class="barClass" />
          </view>
          <view v-if="animated" class="base-skeleton__shimmer" :style="lagStyle(group)" />
        </view>

        <!-- comment：仿 CommentItem（头像 + 昵称/时间行 + 内容行），边距与真评论项同源（#67） -->
        <view
          v-else-if="type === 'comment'"
          class="base-skeleton__comment"
          :class="{ 'base-skeleton__comment--first': group === 1 }"
        >
          <view class="base-skeleton__avatar" :class="barClass" />
          <view class="base-skeleton__lines">
            <view class="base-skeleton__comment-head">
              <view class="base-skeleton__nickbar" :class="barClass" />
              <view class="base-skeleton__timebar" :class="barClass" />
            </view>
            <view
              v-for="(row, rowIndex) in rowList"
              :key="row"
              class="base-skeleton__crow"
              :class="[barClass, { 'base-skeleton__crow--short': rowIndex === rowList.length - 1 }]"
            />
          </view>
        </view>

        <!-- list：通用「可选头像 + 可选标题 + 行」结构（编辑页首屏、我的页等） -->
        <view v-else class="base-skeleton__item">
          <view v-if="avatar" class="base-skeleton__avatar" :class="barClass" />
          <view class="base-skeleton__lines">
            <view v-if="title" class="base-skeleton__title" :class="barClass" />
            <view
              v-for="(row, rowIndex) in rowList"
              :key="row"
              class="base-skeleton__row"
              :class="[barClass, rowMod(rowIndex, !title)]"
            />
          </view>
        </view>
        <view
          v-if="(type === 'list' || type === 'comment') && group < groups.length"
          class="base-skeleton__divider"
        />
      </view>
    </template>
  </view>
</template>

<style lang="scss" scoped>
@keyframes base-skeleton-pulse {
  from {
    opacity: 1;
  }
  to {
    opacity: 0.65;
  }
}

// 扫光带自身宽 60%，-100%→167% 恰好从卡左沿外整体扫到右沿外（百分比相对带自身宽，§2.2 实测）
@keyframes base-skeleton-sweep {
  from {
    transform: translateX(-100%);
  }
  to {
    transform: translateX(167%);
  }
}

.base-skeleton {
  @include flex-column;
  width: 100%;
}

.base-skeleton__group {
  @include flex-column;
}

// card 叠放时卡间与真列表同源 $card-gap
.base-skeleton__group--gap {
  margin-top: $card-gap;
}

// 仿 PlanCard 整卡：同 card mixin（内衬/底色/圆角）+ 同阴影，宽度由外层 PlanList 通栏控制。
// relative + overflow hidden 是给扫光带当裁剪框的：带子被卡圆角裁切（§2.2 实测组合）
.base-skeleton__card {
  @include card;
  position: relative;
  overflow: hidden;
  box-shadow: $shadow-card;
}

// 扫光带：半透明白渐变，白卡底上近乎不可见，扫过 $color-fill 灰条时提亮一道。
// 真实节点 + transform 动画（Skyline 无伪元素，background-position 动画未验，都不用）
.base-skeleton__shimmer {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 60%;
  background-image: linear-gradient(
    100deg,
    rgba(255, 255, 255, 0) 20%,
    rgba(255, 255, 255, 0.75) 50%,
    rgba(255, 255, 255, 0) 80%
  );
  animation: base-skeleton-sweep 1600ms ease-in-out infinite;
}

// detail 形态的每张卡：与详情页 `.plan-detail__card` 同内衬、同 $card-gap 上间距（左右留白归页面）。
// relative + overflow hidden 同 __card：给扫光带当裁剪框
.base-skeleton__block {
  @include card;
  position: relative;
  overflow: hidden;
  width: 100%;
  margin-top: $card-gap;
}

.base-skeleton__head {
  display: flex;
  flex-direction: row;
  align-items: center;
  width: 100%;
}

// 仿 PlanCard 的 `.plan-card__author`：flex:1 把倒计时胶囊顶到最右
.base-skeleton__author {
  display: flex;
  flex-direction: row;
  align-items: center;
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.base-skeleton__nick {
  flex-shrink: 0;
  width: 168rpx;
  height: $skeleton-bar-height-sm;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

// 倒计时胶囊（chip 态）：小档对应 CountDown size=sm，大档对应 size=lg
.base-skeleton__chip {
  flex-shrink: 0;
  width: 120rpx;
  height: $skeleton-bar-height-lg;
  margin-left: $space-2;
  background-color: $color-fill;
  border-radius: $radius-round;
}

.base-skeleton__chip--lg {
  width: 150rpx;
  height: $skeleton-bar-height-xl;
}

.base-skeleton__titlebar {
  width: 78%;
  height: $skeleton-bar-height-lg;
  margin-top: $space-2;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__descbar {
  width: 92%;
  height: $skeleton-bar-height;
  margin-top: $space-1;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

// 比例条：card 用 sm（同 PlanCard 的 VoteRatioBar size=sm），detail 用 lg
.base-skeleton__ratio {
  width: 100%;
  height: $ratio-bar-sm;
  margin-top: $space-3;
  background-color: $color-fill;
  border-radius: $radius-round;
}

.base-skeleton__ratio--lg {
  height: $ratio-bar-lg;
  margin-top: 0;
}

// 比例条下的左右图例（「赞同 60% 12人」/「反对 40% 3人」），与真图例同规格 space-between
.base-skeleton__labels {
  @include flex-between;
  width: 100%;
  margin-top: $space-1;
}

.base-skeleton__label {
  flex-shrink: 0;
  width: 22%;
  height: $skeleton-bar-height-sm;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__label--lg {
  width: 26%;
  height: $skeleton-bar-height;
}

.base-skeleton__label--short {
  width: 18%;
}

.base-skeleton__foot {
  display: flex;
  flex-direction: row;
  align-items: center;
  width: 100%;
  margin-top: $space-2;
}

// 底栏计数（赞同/反对/评论）：font-xs 文本 → sm 档条高
.base-skeleton__stat {
  flex-shrink: 0;
  width: 90rpx;
  height: $skeleton-bar-height-sm;
  margin-right: $space-3;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__item {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
}

.base-skeleton__lines {
  @include flex-column;
  flex: 1;
  overflow: hidden;
}

.base-skeleton__avatar {
  flex-shrink: 0;
  width: $avatar-sm;
  height: $avatar-sm;
  margin-right: $space-2;
  background-color: $color-fill;
  border-radius: $radius-round;
}

// PlanCard 的头像右间距是 $space-1，比评论项紧一档
.base-skeleton__avatar--tight {
  margin-right: $space-1;
}

.base-skeleton__title {
  width: 45%;
  height: $skeleton-bar-height-lg;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__row {
  height: $skeleton-bar-height;
  margin-top: $space-2;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

// flex 下 margin 不折叠，末行缩短只为打破等宽节奏
.base-skeleton__row--short {
  width: 60%;
}

.base-skeleton__row--tight {
  margin-top: 0;
}

.base-skeleton__bar--animated {
  animation: base-skeleton-pulse 1600ms ease-in-out infinite alternate;
}

.base-skeleton__divider {
  height: 1px;
  margin: $space-2 0;
  background-color: $color-border;
}

// 详情页作者行下的浅色细线：同 `.plan-detail__author-divider`
.base-skeleton__hairline {
  width: 100%;
  margin-top: $space-3;
  @include hairline-bottom;
}

// 详情页大标题：同 `.plan-detail__title`（$font-xl × $line-tight ≈ 52rpx）
.base-skeleton__title-xl {
  width: 70%;
  height: $skeleton-bar-height-xl;
  margin-top: $space-3;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__body {
  @include flex-column;
  width: 100%;
  margin-top: $space-4;
}

// 配图三宫格：容器与每格的间距全部照抄详情页 gallery（左右间距挂在每格上，末格不挤宽度）
.base-skeleton__gallery {
  display: flex;
  flex-direction: row;
  width: 100%;
  padding: $space-1 0;
}

.base-skeleton__gallery-item {
  flex: 1;
  min-width: 0;
  padding: 0 $space-1;
}

.base-skeleton__gallery-tile {
  width: 100%;
  aspect-ratio: 1;
  background-color: $color-fill;
  border-radius: $radius-md;
}

// 区块标题行：同 section-head mixin（下衬 $space-3 提供标题→内容间距）
.base-skeleton__section-head {
  @include section-head;
}

.base-skeleton__section-title {
  flex-shrink: 0;
  width: 80rpx;
  height: $skeleton-bar-height;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__section-count {
  flex-shrink: 0;
  width: 40rpx;
  height: $skeleton-bar-height-sm;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

// 赞同/反对两颗按钮：同 VoteActions 的 cell（flex:1 + 左右 $space-1）与 lg 按钮高
.base-skeleton__actions {
  display: flex;
  flex-direction: row;
  align-items: center;
  width: 100%;
  margin-top: $space-3;
}

.base-skeleton__action-cell {
  @include flex-column;
  flex: 1;
  min-width: 0;
  margin: 0 $space-1;
}

.base-skeleton__action {
  width: 100%;
  height: $button-height-lg;
  background-color: $color-fill;
  border-radius: $radius-round;
}

// comment 形态：与 CommentItem 同边距（上下 $space-2、首条 0），头像右间距复用 base avatar（#67）
.base-skeleton__comment {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
  padding: $space-2 0;
}

.base-skeleton__comment--first {
  padding-top: 0;
}

.base-skeleton__comment-head {
  display: flex;
  flex-direction: row;
  align-items: center;
}

.base-skeleton__nickbar {
  width: 40%;
  height: $skeleton-bar-height-sm;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__timebar {
  width: 20%;
  height: $skeleton-bar-height-sm;
  margin-left: $space-2;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__crow {
  width: 90%;
  height: $skeleton-bar-height;
  margin-top: $space-1;
  background-color: $color-fill;
  border-radius: $radius-sm;
}

.base-skeleton__crow--short {
  width: 60%;
}
</style>
