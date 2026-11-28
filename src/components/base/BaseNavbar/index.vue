<script setup lang="ts">
import { computed } from 'vue'
import BaseThemeToggle from '@/components/base/BaseThemeToggle/index.vue'
import { useAppStore } from '@/stores/app'
import { useThemeStore, useThemeSweep } from '@/stores/theme'
import type { Props, Emits } from './types'

const props = withDefaults(defineProps<Props>(), {
  title: '',
  backable: true,
  transparent: false,
  fixed: false,
  guardBack: false,
  themeToggle: false,
  preview: false
})
const emit = defineEmits<Emits>()

// base 组件 import store 的两个例外之一（技术方案 §9.1-4）：导航栏必须读状态栏/胶囊数据
const appStore = useAppStore()
// ghost 撤盘帧：吸边分组 instant 对齐目标色（见 theme.ghostInstant），根节点加 --instant 关掉补间
const themeStore = useThemeStore()
// 例外之二：主题波浪。导航栏自己是承色面，也是波浪的原点所在（延迟≈0），必须作为一个分组。
// 圆盘副本（preview）不注册：变量由页面根 groupVarsStyle 下发，避免与真页 .base-navbar 同名选择器串位。
const liveNavbarSweep = props.preview ? null : useThemeSweep('.base-navbar', props.fixed)
const navbarSweep = computed(() => (liveNavbarSweep ? liveNavbarSweep.value : ''))

const statusStyle = computed(() => `height: ${appStore.statusBarHeight}px;`)
const bodyStyle = computed(() => {
  const rect = appStore.menuButtonRect
  const bodyHeight = appStore.navBarHeight - appStore.statusBarHeight
  let style = `height: ${bodyHeight}px;`
  // 右侧插槽内容不得压到胶囊按钮下面
  // store 里 menuButtonRect 是冻结形状，只有 right/width，左边缘自行推出
  if (rect) style += `padding-right: ${appStore.windowWidth - (rect.right - rect.width)}px;`
  return style
})

function onBack(): void {
  emit('back')
  if (props.guardBack) return
  const pages = getCurrentPages()
  if (pages.length > 1) {
    uni.navigateBack({ delta: 1 })
  }
}
</script>

<template>
  <view
    class="base-navbar"
    :class="{
      'base-navbar--transparent': transparent,
      'base-navbar--fixed': fixed,
      'base-navbar--instant': !preview && themeStore.ghostInstant
    }"
    :style="navbarSweep"
  >
    <view class="base-navbar__status" :style="statusStyle" />
    <view class="base-navbar__body" :style="bodyStyle">
      <view
        v-if="backable"
        class="base-navbar__back"
        hover-class="base-navbar__back--hover"
        @tap="onBack"
      >
        <view class="base-navbar__back-icon" />
      </view>
      <view v-else class="base-navbar__side" />
      <text class="base-navbar__title">{{ title }}</text>
      <view class="base-navbar__right">
        <!-- 主题开关贴在胶囊左侧：转场圆盘的原点就是这个位置（技术方案 §7.1） -->
        <BaseThemeToggle v-if="themeToggle" :preview="preview" />
        <slot name="right" />
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.base-navbar {
  @include theme-wave;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  background-color: $color-navbar;
}

.base-navbar--transparent {
  background-color: transparent;
}

// 文档级滚动页（WebView）吸顶：不随文档滚走；页面自留等高占位（#79）
.base-navbar--fixed {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  z-index: $z-navbar;
}

// ghost 撤盘帧 instant 对齐：关掉根与所有承色子节点的 180ms 补间，撤盘瞬间真页=盘内目标色
.base-navbar--instant,
.base-navbar--instant .base-navbar__title,
.base-navbar--instant .base-navbar__back-icon {
  transition-duration: 0s !important;
}

.base-navbar__status {
  width: 100%;
}

.base-navbar__body {
  position: relative;
  display: flex;
  flex-direction: row;
  align-items: center;
  padding-left: $space-1;
  padding-right: $space-2;
}

.base-navbar__back {
  @include flex-center;
  flex-shrink: 0;
  width: $navbar-back-size;
  height: $navbar-back-size;
}

.base-navbar__back--hover {
  opacity: 0.6;
}

.base-navbar__back-icon {
  @include theme-wave;
  width: $icon-arrow-size;
  height: $icon-arrow-size;
  margin-left: $space-1;
  border-left: $border-width-thick solid $color-text-1;
  border-bottom: $border-width-thick solid $color-text-1;
  transform: rotate(45deg);
}

.base-navbar__side {
  flex-shrink: 0;
  width: $navbar-back-size;
  height: $navbar-back-size;
}

// 标题绝对居中：左右插槽宽度不对称（返回键/胶囊/消息），flex:1 居中会偏左（用户裁定 2026-11-13）
.base-navbar__title {
  @include theme-wave;
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  max-width: 50%;
  text-align: center;
  font-size: $font-lg;
  line-height: 1.2;
  font-weight: $font-weight-semibold;
  color: $color-text-1;
  @include ellipsis-1;
}

.base-navbar__right {
  position: relative;
  z-index: $z-navbar + 1;
  margin-left: auto;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: flex-end;
  min-width: $navbar-back-size;
}
</style>
