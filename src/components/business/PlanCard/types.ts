import type { PlanSummary } from '@/types/models'

export interface Props {
  /** 列表契约的单条数据（< 1KB，不含 blocks/images/options），见技术方案 §8.5 */
  summary: PlanSummary
  /**
   * 外层已知的状态覆盖（PlanStatus 值：0 草稿 / 1 进行中 / 2 已截止 / 3 已删除）。
   * 软删、截止都由云端裁决后传进来，组件只据此置灰，自己不判真实状态（§8.5）。
   * 缺省用 summary.status。
   */
  status?: number
  /** 比例条宽度过渡开关，页面滚动卡顿时可整屏关掉 */
  animated?: boolean
  /**
   * 本实例是主题波圆盘里的副本：子树变量已是目标主题，open-container 的底色 prop
   * 也必须直接取目标主题（applied 要等撤盘才翻），否则半透明已截止卡叠旧色容器显灰。
   */
  ghost?: boolean
}

export type Emits = {
  /**
   * 点击卡片进详情。openContainer 是 open-container 的实例（Skyline 容器转场动画的
   * withOpenContainer 参数），查询失败/超时为 undefined，页面按普通跳转处理。
   */
  (e: 'click', planId: string, openContainer?: unknown): void
  /** 倒计时归零沿（挂载时已截止不触发），页面可顺手 patch/刷新该条 */
  (e: 'expire', planId: string): void
}
