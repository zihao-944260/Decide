import type { TabBarKey } from '@/constants/tabbar'

export interface Props {
  /**
   * 本页是哪一项（首页传 home、Great Ideas 页传 ideas、我的页传 mine）。
   *
   * 它不再等于「高亮哪一项」—— 高亮（滑块位置、图标与文字选中态）读的是 `stores/tabbar.ts` 的
   * `active`：tab 页常驻不重建，各页胶囊只拿自己那一项当身份，滑块才有「从旧格滑到新格」可言。
   * 本 prop 的两个用途：挂载时向 store 认领当前 tab（冷启动直达非首页时靠它掰正 store），
   * 以及让「点自己这一项」成为空操作（不发多余的 `switchTab`）。
   */
  active: TabBarKey
  /**
   * 定位口径，默认 `true` = `position: fixed` 悬浮在页底。
   *
   * 深色模式逐像素揭示圆盘里的副本传 `false` 改成 `absolute`：圆盘外壳是 fixed 且带
   * `border-radius + overflow: hidden`，副本里的 fixed 节点会不会逃出这层裁剪没有可靠口径，
   * 绝对定位则明确以圆盘里那个「视口尺寸盒」为参照 —— 摆出来的位置和 fixed 一模一样，
   * 但一定在盘内。页面本体一行都不传，浅色/深色下的表现一字不改。
   */
  pinned?: boolean
  /**
   * 图标取色口径，默认 `false` = 跟随**已生效**主题（`theme.asset`）。
   *
   * 圆盘副本传 `true`：转场期间 `applied` 还停在旧主题，盘里那一页要的是目标主题的图标，
   * 否则胶囊会在圆盘里带着旧配色跳出来。
   */
  preview?: boolean
}
