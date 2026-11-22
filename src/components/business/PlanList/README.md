# PlanList（T3.4）

首页与「我的」共用的分页列表容器（技术方案 §8.7 / §10）。内部只用 `usePagingList`，
**不 import api、不 import store**：数据源与缓存落点由页面通过 props 注入。

## 契约

| 类型 | 名称                                                      | 说明                                                                                              |
| ---- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| prop | `fetcher: PageFetcher<PlanSummary>`                       | 必填。签名 `(cursor, pageSize) => Promise<PageResult<PlanSummary>>`                               |
| prop | `pageSize?`                                               | 默认 `Limit.PAGE_SIZE`（10）                                                                      |
| prop | `seed?: () => PageResult<PlanSummary> \| null`            | 首屏缓存回填，命中不发请求（我的页切 filter）                                                     |
| prop | `onPage?: (page, append) => void`                         | 每页成功回吐，页面写 store 缓存                                                                   |
| prop | `onError?: (err) => void`                                 | 取数失败透传（toast/埋点），组件自身只渲染重试态                                                  |
| prop | `getId?: (item) => string`                                | 主键，默认 `item.planId`；同时用作 `v-for :key`                                                   |
| prop | `autoLoad?: boolean`                                      | 默认 **false**：组件不自己发请求，首屏由页面调 `reload()`                                         |
| prop | `emptyText?` / `emptyActionText?`                         | 空态文案 / 空态按钮（留空不显示按钮；默认点按钮 = `reload({force:true})`）                        |
| prop | `emptyActionOwned?: boolean`                              | 默认 **false**。true 时点按钮**只 emit `empty-action`**、组件不再内部 reload —— 动作归页面        |
| prop | `animated?`                                               | 透传给 PlanCard 的比例条动画开关                                                                  |
| prop | `lowerThreshold?`                                         | 触底预加载距离（px），默认 60                                                                     |
| prop | `minDragDistance?`                                        | 触发竖向滚动的最小拖动距离（px，透传 scroll-view `min-drag-distance`，手势冲突专用），默认 18 = 微信原生缺省。注：真机实测在设备基库/Skyline `type="list"` 下**未生效**（兼容清单 §2.3），横滑冲突现由下一条机制兜底 |
| prop | `swipeActions?: (item) => SwipeAction[]`             | 默认不传。给「条目 → 按钮列表」的函数，非空的卡包一层 `SwipeDelete`（左滑出右侧按钮条）；按钮按条目算（我的页 created 桶：未截止三颗、已截止一颗）。不传（首页）任何卡都不包 |
| emit | `click(planId)` / `expire(planId)`                   | 原样转发 PlanCard                                                                                 |
| emit | `action(key, planId)`                                 | 左滑按钮条上某颗按钮被点（仅 `swipeActions` 非空时存在）；`key` 是按钮稳定 key（页面分发动作），`planId` 口径与 `getId` 一致 |
| emit | `empty-action()`                                          | 空态按钮点击，仅在 `emptyActionOwned=true` 时发出（`emptyActionText` 得同时给，否则没有按钮可点） |
| emit | `scroll(event)`                                           | 转发内部 `scroll-view` 的滚动事件（页面做 FAB 收起等滚动响应）                                    |

`emptyActionOwned` 存在的理由：我的页四个空态里 `created` 的按钮是「去发布」（跳编辑页），
不是一次注定还是空的重试。为什么不靠组件嗅探「页面挂没挂 `@empty-action`」：
`useAttrs()` 在 mp-weixin 能否看见事件监听器属兼容清单零条目（§2.8 清单没写 ≠ 可用），
显式布尔开关不欠这个验证。代价是 `emptyActionOwned` 与 `@empty-action` 必须成对给，
只给 prop 会造出一个死按钮。

### defineExpose（给 T3.5 / T5.5 编排用，Ref 自动解包）

`list` `loading` `refreshing` `hasMore` `loaded` `error`
`reload(options?)` `refresh()` `loadMore()` `appendItem(item, position?)` `patchItem(id, patch)` `removeItem(id)` `setList(items)` `reset()` `scrollToTop()`

典型用法：`planListRef.value?.patchItem(planId, { commentCount: n + 1 })`、
新建计划成功回来 `appendItem(summary, 'head')`、切 filter `scrollToTop()` 然后 `reload()`。

### `scrollToTop()` 为什么不是 `scroll-top`

Skyline `scroll-view type="list"` 上 **`scroll-top` 不生效**（模拟器实测：值变了、截图逐像素相同），
生效的是 `scroll-into-view` —— 所以组件在滚动内容最前面放一个零高度锚点 `.plan-list__anchor`
（`id = plan-list__top-anchor`），归零就是把这个 id 推给 `scroll-into-view`。
第二个坑：`scroll-into-view` **只在值变化时起作用**，第二次切 tab 再赋同一个字符串不会有动作，
所以实现是先清空、`nextTick` 后再指回锚点。页面不要自己去摸 `scroll-top`，也不要做任何测量
（list 容器内视口外节点取矩形会永久挂起，兼容清单 §2.3）。
谁调它：`useTabScrollReset`（切 tab，从详情页返回不算）与我的页的 `watch(activeFilter)`（切筛选）——
归零时机与理由见 `src/pages/mine/README.md` §2.1。

## 三态（§11.2）

| 条件                          | 呈现                                                    |
| ----------------------------- | ------------------------------------------------------- |
| `!loaded && !error`           | `BaseSkeleton type="card" :count="5"`（五张仿 PlanCard 的整卡，铺出首屏底边半行） |
| `loaded && list 空 && !error` | `BaseEmpty`（可带操作按钮）                             |
| `error`（首屏失败）           | 骨架屏收起，底部 `BaseLoadMore status="error"` 点击重试 |
| `loading` 且已有数据          | `BaseLoadMore status="loading"`                         |
| `!hasMore` 且有数据           | `BaseLoadMore status="nomore"`                          |
| 空闲且还有下一页              | 底部不显示（等 `scrolltolower`）                        |

**骨架独占（用户裁定 2026-11-13）**：reload（含下拉刷新）请求路径先清 `list`/`error`，模板用
`<template v-else>` 包真列表 + BaseLoadMore ⇒ 骨架屏与真数据永不同屏；刷新期间整屏只有骨架。

## 页面接线示例

```ts
// 首页：fetcher 要包一次，api 的入参是 PageQuery，PageFetcher 要的是 (cursor, pageSize)
const fetcher: PageFetcher<PlanSummary> = (cursor, pageSize) => fetchPlanList({ cursor, pageSize })

const planListRef = ref<InstanceType<typeof PlanList> | null>(null)
function onPage(page: PageResult<PlanSummary>, append: boolean): void {
  planStore.setHomePage(page, append) // 也有的页面用 seed 回填：() => planStore.home
}
onLoad(() => planListRef.value?.reload())
```

```ts
// 我的页：filter 变了换 fetcher 引用即可，seed 指向对应 bucket
const fetcher: PageFetcher<PlanSummary> = (cursor, pageSize) =>
  fetchMyPlans({ cursor, pageSize, filter: activeFilter.value })
// :seed="() => planStore.myLists[activeFilter]"  :on-page="(p, append) => planStore.setMyPage(activeFilter, p, append)"
```

## Skyline / 性能注意

- 根节点是 `scroll-view type="list"`，**页面根必须 `@include page-root`（flex 纵向）**，否则 `flex: 1` 拿不到高度。
- 列表内零测量：不碰 SelectorQuery / boundingClientRect（虚拟化视口外节点会永久挂起，兼容清单 §2.3）。
- 下拉刷新用 `refresher-enabled` + `:refresher-triggered="refreshing"`。状态机口径：`refresh()` 不忽略
  busy 时的下拉手势（reload 以 seq 作废在途请求接管）；reload 全程保持 refreshing=true，run() finally 的
  true→false 才是原生 spinner 的收回信号——提前复位会永久卡在刷新态（2026-11-13 实测修复）。
- 卡片间距挂在 `.plan-list__item` 行上而不是容器上（底部 padding `$card-gap: 40rpx`），页面想通栏不必覆盖组件样式。
  首卡**上**间距由滚动内容首节点 `.plan-list__top { height: $card-gap }` 提供（滚动内容里 :first-child 不可靠，垫真实节点）；
  首页 navbar→首卡 / 我的 tabs→首卡实测 20.8px≈40rpx。页面侧不要再给列表上方叠 margin（我的页 `__tabs` margin-bottom 已删）。
- `scroll` 必须由组件显式 `triggerEvent` 转发：小程序的原生事件**不跨自定义组件边界**，
  页面写 `@scroll` 只会在组件宿主标签上生成一个 `bindscroll`，内部 `scroll-view` 不转发就永远不触发。
  页面侧自带节流（首页 120ms + 4px 死区），组件这里逐帧透传、不做判定，免得两处节流口径不一致。
- `refresher` 在 Skyline 下的默认刷新头表现未实测（兼容清单只验过 `type="list"` 滚动本身），真机阶段随 M0 一起复核。
- **横滑期间关竖向滚动**：`scroll-y` 绑定为 `swipingCount === 0` —— 任意 SwipeDelete 实例横向接管
  （`@swiping-change(true)`）计数 +1、手势结束/卸载扣回（计数制，多卡独立），单键版真机验证过。
  **前提（2026-11-21 三键版踩坑）**：计数变化触发本组件重渲染，重渲染时 `rowActions` 必须回
  **同一个数组引用**（按条目对象身份缓存）——新数组流进 SwipeDelete 会让子组件重渲染、
  Skyline 掐断在途手势，左滑整体失效。兼容清单 §2.3 两条目。
