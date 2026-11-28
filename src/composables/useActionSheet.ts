import { computed } from 'vue'
import { useFeedbackStore, type SheetRequest } from '@/stores/feedback'
import { useThemeStore } from '@/stores/theme'
import { logger } from '@/utils/logger'

/** 浅色保留原生菜单，深色走 feedback store + 页面里的 BaseActionSheet。 */

function nativeSheet(itemList: string[], alertText?: string): Promise<number> {
  return new Promise((resolve) => {
    uni.showActionSheet({
      itemList,
      alertText,
      success: (res) => resolve(res.tapIndex),
      fail: (err) => {
        logger.debug('useActionSheet', 'dismissed', err)
        resolve(-1)
      }
    })
  })
}

export function useActionSheet() {
  const feedback = useFeedbackStore()
  const theme = useThemeStore()
  return {
    /** store 里的受控状态，页面直接绑给 BaseActionSheet（computed 保证 store 换对象后仍指向最新） */
    state: computed(() => feedback.sheet),
    /**
     * 受控菜单。`actions` 用的就是 `BaseActionSheet` 的 `ActionSheetItem`（text/desc/disabled/danger/key），
     * 所以页面可以把手上的数组同时喂给 `open()` 和 `<BaseActionSheet :actions>`，中间不需要 map 一层。
     */
    open: (request: SheetRequest): Promise<number> => feedback.openSheet(request),
    close: () => feedback.pickSheet(-1),
    /** BaseActionSheet 的 select/cancel 事件回调 */
    resolve: (index: number) => feedback.pickSheet(index),
    openNative: (itemList: string[], alertText?: string): Promise<number> =>
      theme.applied === 'dark'
        ? feedback.openSheet({
            title: alertText,
            actions: itemList.map((text) => ({ text }))
          })
        : nativeSheet(itemList, alertText)
  }
}
