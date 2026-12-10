// UI fault injection only. Real RSS integration is recorded separately.
async page => {
  const live = await (await page.request.get('http://localhost:18080/api/v1/news/feed?limit=12')).json()
  const results = []
  for (const scenario of ['partial', 'all-failed-cached', 'unavailable', 'empty', 'loading', 'network-error']) {
    await page.route('**/api/v1/news/feed*', async route => {
      if (scenario === 'network-error') return route.abort('failed')
      const state = { ...live.state, status: scenario === 'partial' || scenario === 'all-failed-cached' ? 'partial' : scenario,
        updating: scenario === 'loading', retry_after: 0, can_refresh: scenario !== 'loading',
        failed_sources: ['all-failed-cached', 'unavailable'].includes(scenario) ? live.state.source_count : scenario === 'partial' ? 2 : 0 }
      const items = ['partial', 'all-failed-cached'].includes(scenario) ? live.items : []
      state.total = items.length ? live.state.total : 0
      if (scenario === 'loading') state.last_success_at = null
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...live, items, next_cursor: null, state }) })
    })
    await page.reload()
    if (scenario === 'network-error') await page.locator('.news-tile [role=alert]').waitFor()
    else if (scenario === 'loading') await page.getByText('Получаем свежие публикации…', { exact: true }).waitFor()
    else await page.waitForFunction(() => !document.querySelector('.news-tile')?.textContent.includes('Получаем свежие публикации…'))
    for (const [width, height] of [[1440, 900], [768, 1024], [390, 844]]) {
      await page.setViewportSize({ width, height })
      for (const theme of ['light', 'dark']) {
        if (await page.locator('html').getAttribute('data-theme') !== theme) await page.locator('.theme-toggle').click()
        await page.locator('.news-tile').screenshot({ path: `artifacts/stage5/screenshots/state-${scenario}-${theme}-${width}x${height}.png`, scale: 'css' })
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
        if (overflow) throw new Error(`${scenario} overflows at ${width}/${theme}`)
        results.push({ scenario, width, height, theme, overflow })
      }
    }
    await page.unroute('**/api/v1/news/feed*')
  }
  await page.reload()
  await page.locator('.news-list a').first().waitFor()
  return { screenshots: results.length, states: [...new Set(results.map(row => row.scenario))], noOverflow: results.every(row => !row.overflow) }
}
