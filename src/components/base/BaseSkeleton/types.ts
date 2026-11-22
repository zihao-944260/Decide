export type BaseSkeletonType = 'card' | 'list' | 'detail' | 'comment'

export interface Props {
  /** 每组文本行数；detail 形态下是正文段落的行数 */
  rows?: number
  /** 是否显示头像占位（仅 list 形态；card/comment/detail 的作者头像恒定画出） */
  avatar?: boolean
  /** list 形态是否在行上方画一条标题占位（标题在时首行不再吃掉上间距） */
  title?: boolean
  /**
   * 形态：card=仿 PlanCard 的整卡（作者行/标题/摘要/比例条/一条底栏元信息 + 扫光带）；
   * list=多组带分隔线的行；comment=仿 CommentItem 的评论项；
   * detail=仿计划详情页的整页骨架（作者/标题/正文卡 + 配图卡 + 表决卡 + 评论卡）。
   * §11.1「骨架屏代替白屏」
   */
  type?: BaseSkeletonType
  /** 重复组数：card=卡片张数、list=行组数、comment=评论条数、detail=评论卡里的评论条数 */
  count?: number
  /** 动效开关：呼吸（opacity）+ card/detail 形态的扫光带（transform，按组错峰），纯 CSS；关闭可同时降载 */
  animated?: boolean
}
