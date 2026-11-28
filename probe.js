// eslint-disable-next-line @typescript-eslint/no-require-imports -- standalone CommonJS debug script
const A = require('miniprogram-automator')

async function readCards(mp) {
  try {
    return await mp.evaluate(
      () =>
        new Promise((res) => {
          wx.createSelectorQuery()
            .selectAll('.plan-card')
            .fields(
              {
                computedStyle: [
                  'background-color',
                  'opacity',
                  'transition-duration',
                  'transition-property'
                ],
                dataset: true
              },
              (o) => {
                const arr = Array.isArray(o) ? o : []
                res(
                  JSON.stringify(
                    arr.slice(0, 3).map((x) =>
                      x
                        ? {
                            cls: (x.dataset && x.dataset.class) || x['class'] || '',
                            bg: x['background-color'],
                            op: x['opacity'],
                            td: x['transition-duration'],
                            tp: x['transition-property']
                          }
                        : null
                    )
                  )
                )
              }
            )
            .exec()
        })
    )
  } catch (e) {
    return '(query 失败:' + e.message + ')'
  }
}

async function main() {
  const mp = await A.connect({
    projectPath: '/Users/duan/Desktop/Decide/dist/dev/mp-weixin',
    wsEndpoint: 'ws://localhost:9422',
    timeout: 25000
  })
  const page = await mp.currentPage()
  const pageName = await page.path().catch(() => '?')
  console.log('currentPage =', pageName)

  // 确认 .home 是否存在（判断是否首页）
  let homeFound = false
  try {
    const h = await page.$('.home')
    homeFound = !!h
  } catch {}
  console.log('首页 .home 找到 =', homeFound)

  const series = []
  for (let i = 0; i < 40; i++) {
    let instant = false
    let homeClass = ''
    try {
      const home = await page.$('.home')
      if (home) {
        homeClass = (await home.property('class')) || ''
        instant = /home--instant/.test(homeClass)
      }
    } catch {}
    const card = await readCards(mp)
    series.push({ i, instant, homeClass, card })
    await new Promise((r) => setTimeout(r, 40))
  }

  const idx = series.findIndex((s) => s.instant)
  console.log('\n=== 撤盘帧 (instant=true) 附近 ===')
  for (let k = Math.max(0, idx - 3); k < Math.min(series.length, idx + 4); k++) {
    const s = series[k]
    console.log(
      '帧' + String(s.i).padStart(2),
      'instant=' + s.instant,
      'homeClass=' + (s.homeClass || '(empty)')
    )
    console.log('  cards=' + s.card)
  }
  setTimeout(() => process.exit(0), 300)
}

main().catch((e) => {
  console.log('CONN ERR', e.message)
  process.exit(1)
})
