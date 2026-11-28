# BaseSkeleton

骨架屏（§11.1「骨架屏代替白屏」）。只画形状不画内容，尺寸全部取自 tokens 并**按真实内容的行盒算**
（条高 = 字号 × 行高，间距 = 真组件的同一笔 margin/padding），因此骨架换成真内容时不跳版。

四种形态：

| type      | 结构                                                                                                                                                                                  | 典型场景             |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| `card`    | `count` 张仿 `PlanCard` 的整卡（中度合并）：作者行（头像 + 昵称 + 倒计时胶囊）/ 标题 / 摘要 / 比例条 / 一条底栏元信息，另叠一条扫光带（不画封面：不是每条计划都有封面，画了反而误导） | 首页、我的页首屏     |
| `list`    | `count` 组「可选头像 + 可选标题 + `rows` 行」，组间 1px 分隔线，无外框                                                                                                                | 编辑页首屏、通用列表 |
| `comment` | `count` 条仿 `CommentItem`：头像 + 昵称/时间行 + `rows` 行内容                                                                                                                        | 评论区首屏           |
| `detail`  | 仿计划详情页的整页骨架：作者/标题/正文卡 → 配图三宫格卡 → 表决卡（区块标题 + 大号比例条 + 两颗按钮）→ 评论卡，四张卡各叠一条错峰扫光带                                                | 计划详情页           |

`detail` 形态自带每张卡的内衬（`card` mixin）与 `$card-gap` 上间距，页面只需给左右留白
（`padding: 0 $space-3`），宽度就与 `.plan-detail__card` 逐格对齐。

## Props

| prop       | 类型                                        | 默认     | 说明                                                                                                                           |
| ---------- | ------------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `rows`     | `number`                                    | `3`      | 每组文本行数（`detail` 是正文段落行数），末行缩短为 60% 打破等宽节奏                                                           |
| `avatar`   | `boolean`                                   | `false`  | 头像占位圆；只对 `list` 生效，其余形态的作者头像按真内容恒定画出                                                               |
| `title`    | `boolean`                                   | `false`  | `list` 形态是否在行上方画一条标题占位                                                                                          |
| `type`     | `'card' \| 'list' \| 'comment' \| 'detail'` | `'card'` | 形态                                                                                                                           |
| `count`    | `number`                                    | `3`      | 重复组数：卡片张数 / 行组数 / 评论条数（`detail` 是评论卡里的评论条数）                                                        |
| `animated` | `boolean`                                   | `true`   | 动效开关：呼吸（`opacity` 慢速起伏）+ `card`/`detail` 形态的扫光带（`transform` 横扫、按组 0/400/800/1200ms 四档错峰），纯 CSS |

## Emits

无。

## Slots

无。

## 示例

```vue
<!-- 列表首屏：五张与真卡同结构的整卡，铺出底边半行（骨架卡 143.6 + 间距 20.8，容器 757px 时五张刚好溢出） -->
<scroll-view class="home__scroll" type="list">
  <BaseSkeleton v-if="showSkeleton" type="card" :count="5" />
  <BaseEmpty v-else-if="list.length === 0" text="还没有计划" action-text="去发起" @action="goCreate" />
  <view v-else>
    <PlanCard v-for="p in list" :key="p.id" :plan="p" />
    <BaseLoadMore :status="footerStatus" @retry="loadMore" />
  </view>
</scroll-view>

<!-- 详情页首屏：整页四卡骨架，页面只提供左右留白 -->
<view class="plan-detail__skeleton">
  <BaseSkeleton type="detail" :rows="5" :count="2" />
</view>

<!-- 评论区分页加载中 -->
<BaseSkeleton type="comment" avatar :rows="2" :count="3" />
```

## 注意

- 呼吸是 CSS `@keyframes` + `opacity`，扫光是**真实节点** `.base-skeleton__shimmer`（绝对定位渐变带 + `transform: translateX`，被卡容器 `overflow:hidden` + 圆角裁切）——全部是兼容清单 §2.2 实测可用组合；不用伪元素，也不动未验证的 `background-position`。长列表可传 `:animated="false"` 降载。
- 骨架节点是纯 `view`，不含文字，因此不受「文字必须包 `<text>`」约束；宽度用百分比/rpx、高度走 `$skeleton-bar-height*` 四档 token。
- 配图格子用 `aspect-ratio`（与 `BaseImage` 同一套写法），宽度跟着卡片走，不写死高度。
- 骨架与真内容的对应关系是**逐块对齐**的：改 `PlanCard` / 详情页结构时，这里的形状要同步改，否则替换那一刻会跳版。
