let activeSwipe: (() => void) | null = null

export function activateSwipe(close: () => void): void {
  if (activeSwipe && activeSwipe !== close) activeSwipe()
  activeSwipe = close
}

export function deactivateSwipe(close: () => void): void {
  if (activeSwipe === close) activeSwipe = null
}
