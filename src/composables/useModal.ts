import { computed } from 'vue'
import { useFeedbackStore, type DialogRequest } from '@/stores/feedback'
import { useThemeStore } from '@/stores/theme'
import { logger } from '@/utils/logger'

/** 浅色保留原生弹窗，深色走页面内的 BaseModal，避免原生弹窗不跟随手动主题。 */

export interface ConfirmOptions {
  title?: string
  content: string
  confirmText?: string
  cancelText?: string
}

function nativeConfirm(options: ConfirmOptions): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title: options.title ?? '提示',
      content: options.content,
      confirmText: options.confirmText ?? '确定',
      cancelText: options.cancelText ?? '取消',
      success: (res) => resolve(Boolean(res.confirm)),
      fail: (err) => {
        logger.warn('useModal', 'showModal fail', err)
        resolve(false)
      }
    })
  })
}

export function useModal() {
  const feedback = useFeedbackStore()
  const theme = useThemeStore()
  const confirm = (options: ConfirmOptions): Promise<boolean> =>
    theme.applied === 'dark' ? feedback.openDialog(options) : nativeConfirm(options)
  return {
    state: computed(() => feedback.dialog),
    confirm,
    alert: (content: string, title = '提示'): Promise<boolean> =>
      confirm({ title, content, cancelText: '知道了' }),
    confirmCustom: (request: DialogRequest): Promise<boolean> => feedback.openDialog(request),
    resolve: (confirmed: boolean): void => {
      if (confirmed) feedback.confirmDialog()
      else feedback.closeDialog()
    },
    closeCustom: () => feedback.closeDialog()
  }
}
