// vitest 下 shim uni-app / uni 全局，让 theme store 与组件在 Node 里可跑
const uniShim = {
  getSystemInfoSync: () => ({
    windowWidth: 375,
    windowHeight: 667,
    statusBarHeight: 44,
    platform: 'devtools'
  }),
  createSelectorQuery: () => ({
    in: () => uniShim.createSelectorQuery(),
    select: () => ({
      boundingClientRect: (_cb?: (r: unknown) => void) => ({
        fields: (_f: unknown, cb?: (r: unknown) => void) => cb?.(null),
        exec: () => undefined
      })
    }),
    selectAll: () => ({
      fields: (_f: unknown, cb?: (r: unknown) => void) => cb?.(null)
    }),
    fields: (_f: unknown, cb?: (r: unknown) => void) => cb?.(null),
    selectViewport: () => ({
      scrollOffset: (cb?: (r: unknown) => void) => cb?.({ scrollTop: 0 })
    })
  }),
  setStorageSync: () => {},
  getStorageSync: () => ''
}
;(globalThis as Record<string, unknown>).uni = uniShim

// @dcloudio/uni-app 的页面生命周期（theme store useThemeGhost 用）
import { vi } from 'vitest'
vi.mock('@dcloudio/uni-app', () => ({
  onShow: (fn: unknown) => fn,
  onHide: (fn: unknown) => fn
}))
