<script setup lang="ts">
/**
 * 主题开关（深色模式技术方案 §6.7 / §9 T2）。
 *
 * 图标全靠真实节点画（工程禁伪元素，Skyline 也没有 mask 可用，spike S2 实测）：
 * 浅色态太阳 = 圆盘 + 8 根辐射条；深色态月亮 = 圆盘 + 一块与导航栏同色的挖除圆。
 * 形变严格分两段：先收束成圆，再展开目标图形，避免旧/新图形叠加；颜色在形变起点一次落定。
 * 开关浮在波浪副本之上，只保留一份图标，避免两份 DOM 在不同渲染帧启动。
 *
 * 与 BaseNavbar / BaseTabBar 一样读 store（技术方案 §9.1-4 既有先例）：
 * 主题和导航栏高度一样，是应用级状态，从每页往下透传只会漏。
 */
import { computed } from 'vue'
import { useThemeStore } from '@/stores/theme'

const props = withDefaults(defineProps<{ preview?: boolean }>(), { preview: false })
const theme = useThemeStore()
const showSun = computed(
  () => (theme.iconMorphStarted ? theme.resolved : theme.applied) === 'light'
)
const RAYS = [0, 45, 90, 135, 180, 225, 270, 315]

function onTap(): void {
  if (!props.preview && !theme.waveOn) theme.toggle()
}
</script>

<template>
  <view
    id="theme-toggle"
    class="base-theme-toggle"
    :class="{ 'base-theme-toggle--sun': showSun }"
    :style="theme.iconMorphStarted ? theme.groupVarsStyle : ''"
    hover-class="base-theme-toggle--hover"
    @tap="onTap"
  >
    <view class="theme-disc" />
    <view v-for="angle in RAYS" :key="angle" class="sun-ray" :style="`--ray-angle: ${angle}deg;`" />
    <view class="moon-cut" />
  </view>
</template>

<style lang="scss" scoped>
.base-theme-toggle {
  @include flex-center;
  position: relative;
  z-index: $z-navbar + 1;
  flex-shrink: 0;
  width: $navbar-back-size;
  height: $navbar-back-size;
}

.base-theme-toggle--hover {
  opacity: 0.6;
}

.theme-disc {
  position: absolute;
  left: calc(50% - 13rpx);
  top: calc(50% - 21rpx);
  width: 36rpx;
  height: 36rpx;
  border-radius: 50%;
  background-color: $color-text-2;
  transition-property: left, top, width, height;
  transition-duration: 180ms;
  transition-timing-function: linear;
  transition-delay: 180ms;
}

.sun-ray {
  position: absolute;
  left: calc(50% - 2rpx);
  top: calc(50% - 5rpx);
  width: 4rpx;
  height: 10rpx;
  border-radius: $radius-round;
  background-color: $color-text-2;
  opacity: 0;
  transform: rotate(var(--ray-angle)) translateY(-8rpx) scale(0);
  transition-property: transform, opacity;
  transition-duration: 180ms;
  transition-timing-function: linear;
  transition-delay: 0s;
}

.moon-cut {
  position: absolute;
  left: calc(50% + 1rpx);
  top: calc(50% - 25rpx);
  width: 32rpx;
  height: 32rpx;
  border-radius: 50%;
  background-color: $color-navbar;
  transition-property: left;
  transition-duration: 180ms;
  transition-timing-function: linear;
  transition-delay: 0s;
}

.base-theme-toggle--sun .theme-disc {
  left: calc(50% - 10rpx);
  top: calc(50% - 10rpx);
  width: 20rpx;
  height: 20rpx;
}

.base-theme-toggle--sun .sun-ray {
  opacity: 1;
  transform: rotate(var(--ray-angle)) translateY(-16rpx) scale(1);
  transition-delay: 180ms;
}

.base-theme-toggle--sun .moon-cut {
  left: calc(50% + 22rpx);
}
</style>
