const STEP_MS = 33

Component({
  properties: {
    active: { type: Boolean, value: false },
    x: { type: Number, value: 0 },
    y: { type: Number, value: 0 },
    radius: { type: Number, value: 0 },
    duration: { type: Number, value: 850 },
    viewportWidth: { type: Number, value: 375 },
    viewportHeight: { type: Number, value: 667 }
  },

  data: {
    discStyle: '',
    pageStyle: ''
  },

  observers: {
    active(active) {
      this._wantActive = active
      if (active) {
        wx.nextTick(() => this.start())
      } else {
        this.stop()
      }
    },
    'x,y,radius,viewportWidth,viewportHeight'() {
      this.syncBaseStyles()
      this.syncShared()
    }
  },

  attached() {
    this._wantActive = this.data.active
    this._renderer = ''
    this.syncBaseStyles()
    this.bindWorklet()
    if (this._wantActive) this.start()
  },

  detached() {
    this.stop()
  },

  methods: {
    bindWorklet() {
      if (!wx.worklet || typeof this.applyAnimatedStyle !== 'function') {
        this._workletReady = false
        return
      }

      this._binding = true
      this._progress = wx.worklet.shared(0)
      this._geometry = wx.worklet.shared({
        x: this.data.x,
        y: this.data.y,
        radius: this.data.radius,
        viewportWidth: this.data.viewportWidth,
        viewportHeight: this.data.viewportHeight
      })
      this._styleIds = []

      const progress = this._progress
      const geometry = this._geometry
      let bound = 0

      const onBound = (res) => {
        const styleId = typeof res === 'number' ? res : res?.styleId
        if (typeof styleId !== 'number') return
        this._styleIds.push(styleId)
        bound += 1
        if (bound !== 2) return
        this._binding = false
        this._workletReady = true
        clearTimeout(this._bindTimer)
        if (this._wantActive && !this._renderer) this.start()
      }

      try {
        this.applyAnimatedStyle(
          '.theme-wave__disc',
          () => {
            'worklet'
            const p = Math.max(progress.value, 0.001)
            const r = geometry.value.radius * p
            const left = geometry.value.x - r
            const top = geometry.value.y - r
            return {
              left: `${left}px`,
              top: `${top}px`,
              width: `${r * 2}px`,
              height: `${r * 2}px`
            }
          },
          { immediate: true },
          onBound
        )
        this.applyAnimatedStyle(
          '.theme-wave__page',
          () => {
            'worklet'
            const p = Math.max(progress.value, 0.001)
            const r = geometry.value.radius * p
            return {
              left: `${-(geometry.value.x - r)}px`,
              top: `${-(geometry.value.y - r)}px`
            }
          },
          { immediate: true },
          onBound
        )
      } catch {
        this._binding = false
        this._workletReady = false
        return
      }

      this._bindTimer = setTimeout(() => {
        if (this._workletReady) return
        this._binding = false
        this._workletReady = false
        if (this._wantActive && !this._renderer) this.start()
      }, 300)
    },

    syncBaseStyles() {
      const { x, y, radius, viewportWidth, viewportHeight } = this.data
      this.setData({
        discStyle:
          `left: ${x - radius}px; top: ${y - radius}px;` +
          `width: ${radius * 2}px; height: ${radius * 2}px;`,
        pageStyle: `left: 0; top: 0; width: ${viewportWidth}px; height: ${viewportHeight}px;`
      })
    },

    syncShared() {
      if (!this._workletReady) return
      this._geometry.value = {
        x: this.data.x,
        y: this.data.y,
        radius: this.data.radius,
        viewportWidth: this.data.viewportWidth,
        viewportHeight: this.data.viewportHeight
      }
    },

    start() {
      if (!this._wantActive || this._renderer) return
      if (this._binding) return
      if (!this._workletReady) {
        this.startFallback()
        return
      }
      this.stopFallback()
      this.syncBaseStyles()
      wx.worklet.cancelAnimation(this._progress)
      this.syncShared()
      this._progress.value = 0
      this._progress.value = wx.worklet.timing(1, {
        duration: this.data.duration,
        easing: wx.worklet.Easing.linear
      })
      this._renderer = 'worklet'
      this.triggerEvent('renderer', { renderer: this._renderer })
      // Worklet 动画完成检测：runOnJS 在组件作用域不可用（compileWorklet 不转换组件文件），
      // 改用 50ms 轮询 _progress.value，到达 1 时发 done。轮询间隔远小于 STEP_MS，不影响视觉。
      this._workletPoll = setInterval(() => {
        if (!this._wantActive || this._renderer !== 'worklet') {
          clearInterval(this._workletPoll)
          this._workletPoll = null
          return
        }
        if (this._progress.value >= 1) {
          clearInterval(this._workletPoll)
          this._workletPoll = null
          this.triggerEvent('done')
        }
      }, 50)
    },

    onWorkletComplete(completed) {
      if (!completed || !this._wantActive || this._renderer !== 'worklet') return
      this.triggerEvent('done')
    },

    startFallback() {
      this.stopFallback()
      this._renderer = 'fallback'
      this.triggerEvent('renderer', { renderer: this._renderer })
      const started = Date.now()
      const tick = () => {
        if (!this._wantActive || this._renderer !== 'fallback') return
        const p = Math.min(1, (Date.now() - started) / this.data.duration)
        this.renderFallback(p)
        if (p < 1) {
          this._fallbackTimer = setTimeout(tick, STEP_MS)
        } else if (this._wantActive && this._renderer === 'fallback') {
          this.triggerEvent('done')
        }
      }
      tick()
    },

    renderFallback(p) {
      const r = this.data.radius * p
      this.setData({
        discStyle:
          `left: ${this.data.x - r}px; top: ${this.data.y - r}px;` +
          `width: ${r * 2}px; height: ${r * 2}px;`,
        pageStyle:
          `left: ${-(this.data.x - r)}px; top: ${-(this.data.y - r)}px;` +
          `width: ${this.data.viewportWidth}px; height: ${this.data.viewportHeight}px;`
      })
    },

    stopFallback() {
      clearTimeout(this._fallbackTimer)
      this._fallbackTimer = null
    },

    stop() {
      this._wantActive = false
      this.stopFallback()
      if (this._workletPoll) {
        clearInterval(this._workletPoll)
        this._workletPoll = null
      }
      if (this._workletReady) {
        // 撤盘只停动画，**不**把 _progress 归 0：归 0 会让 Worklet 把满盘瞬时算成 0 尺寸，
        // 而外层 display:none（theme-wave--hidden）若比 progress 归 0 晚一帧落地，就先闪一帧 0 尺寸空盘。
        // 撤盘那帧整块由 display:none 直接隐藏（满盘被整块裁掉），progress 保持 1 冻结即可，无视觉跳变。
        wx.worklet.cancelAnimation(this._progress)
      }
      this._renderer = ''
    }
  }
})
