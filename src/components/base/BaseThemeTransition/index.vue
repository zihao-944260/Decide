<script setup lang="ts">
/**
 * 深色 / 浅色切换的波浪驱动器（深色模式技术方案 §7）。
 *
 * 波形写在页面根容器的 background-image 上（theme.rootStyle），内容分组的换色由各自绑的
 * theme.useThemeSweep 下发。这里负责「什么时候起波、原点在哪」；首页开关也挂在这里，避免被圆盘副本遮住。
 *
 * 为什么不是圆盘：
 * - 参考实现的逐像素揭示要 mask-image / snapshot，本环境实测都不成立（spike S2/S2′/S3）。
 * - 独立圆盘节点要能「盖住旧底色、又不盖住内容」。z-index:-1 在 Skyline 里整个不渲染
 *   （spike z2：盘矩形内绿像素 1/65195），z-index:0 又会盖住没有层级的正文；
 *   而背景天然画在内容之下 —— 所以让根容器自己画这一层，一层都不用赌。
 * - 波锋的 8px 抗锯齿软边由 radial-gradient 的三个色标给出（mask 拿不到时的替代，spike g1/g2/g3 实测半径可持续增长）。
 *
 * 每页根容器内放一个本组件即可：fixed / 自定义属性都能从根容器继承（spike S1b），
 * 主题状态全走 store，页面不用透传 props。
 */
import { computed, onUnmounted, watch } from 'vue'
import BaseThemeToggle from '@/components/base/BaseThemeToggle/index.vue'
import { useAppStore } from '@/stores/app'
import { useThemeStore } from '@/stores/theme'

const props = withDefaults(defineProps<{ showToggle?: boolean }>(), { showToggle: false })
const theme = useThemeStore()
const app = useAppStore()

/** 原点 = 导航栏里的开关中心（胶囊左缘再往左一个按钮位），视口坐标 */
const origin = computed(() => {
  const rect = app.menuButtonRect
  const capsuleLeft = rect ? rect.right - rect.width : app.windowWidth - 12
  return {
    x: capsuleLeft - (app.windowWidth * 88) / 1500,
    y: app.statusBarHeight + (app.navBarHeight - app.statusBarHeight) / 2
  }
})

const toggleStyle = computed(() => {
  const radius = (app.windowWidth * 88) / 1500
  return `left: ${origin.value.x - radius}px; top: ${origin.value.y - radius}px;`
})

watch(
  () => theme.pending,
  (isPending) => {
    if (!isPending) return
    if (!theme.animate) {
      theme.commit()
      return
    }
    theme.startWave(origin.value)
  }
)

onUnmounted(() => {
  theme.clearWave()
  // 页面在转场中途被卸载时，不能让 applied 永远追不上 resolved
  if (theme.pending) theme.commit()
})
</script>

<template>
  <view v-if="props.showToggle" class="base-theme-transition__toggle" :style="toggleStyle">
    <BaseThemeToggle />
  </view>
  <view class="base-theme-wave" />
</template>

<style lang="scss" scoped>
.base-theme-transition__toggle {
  position: fixed;
  z-index: $z-navbar + 1;
  width: 88rpx;
  height: 88rpx;
}

/* 零尺寸占位：组件必须存在于模板里才能跑上面的时序，但它不产生任何像素 */
.base-theme-wave {
  position: absolute;
  width: 0;
  height: 0;
  overflow: hidden;
}
</style>
