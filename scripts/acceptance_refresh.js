// Playwright MCP only. Real RSS/cache operations; only the final feed response is held for the screenshot.
async page => {
  const results = [], responses = []
  const listener = r => { if (/\/api\/v1\/(news\/(refresh|status)|recommendations\/feed)/.test(r.url())) responses.push({url:r.url().replace('http://localhost:28080',''),status:r.status()}) }
  page.on('response',listener)
  let release, entered
  const gate = new Promise(resolve=>{release=resolve})
  const ready = new Promise(resolve=>{entered=resolve})
  let payload
  await page.route('**/api/v1/recommendations/feed?*',async route=>{
    const response=await route.fetch();payload=await response.json();entered();await gate;await route.fulfill({response})
  })
  try {
    await page.locator('.news-tile').evaluate(el=>el.scrollIntoView({block:'start'}))
    const ids=await page.locator('.news-list > li').evaluateAll(xs=>xs.map(x=>x.dataset.newsId))
    const oldTime=await page.locator('.news-updated time').getAttribute('datetime')
    await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
    await ready
    await page.locator('.news-overlay').waitFor()
    const link=page.locator('.news-list h4 a').first()
    await link.evaluate(el=>el.focus())
    results.push({overlay:{visible:await page.locator('.news-loader').isVisible(),
      buttonDisabled:await page.getByRole('button',{name:'Обновить ленту',exact:true}).isDisabled(),
      inert:await page.locator('.news-content').getAttribute('inert'),
      ariaBusy:await page.locator('.news-content').getAttribute('aria-busy'),
      oldDOMRetained:JSON.stringify(ids)===JSON.stringify(await page.locator('.news-list > li').evaluateAll(xs=>xs.map(x=>x.dataset.newsId))),
      keyboardFocusBlocked:await link.evaluate(el=>document.activeElement!==el),
      calendarEnabled:await page.getByRole('button',{name:'Сегодня',exact:true}).isEnabled()}})
    await page.screenshot({path:'docs/screenshots/news-refresh-overlay.png'})
    release()
    await page.locator('.news-overlay').waitFor({state:'hidden'})
    results.push({firstRefresh:{oldTime,newTime:await page.locator('.news-updated time').getAttribute('datetime'),
      atomicServerOrder:JSON.stringify(payload.items.map(x=>x.id))===JSON.stringify(await page.locator('.news-list > li').evaluateAll(xs=>xs.map(x=>x.dataset.newsId)))}})
  } finally {release();await page.unrouteAll({behavior:'ignoreErrors'})}
  const firstRequests=[...responses];responses.length=0
  await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
  await page.locator('.news-overlay').waitFor({state:'hidden'})
  results.push({firstRequests,secondRequests:[...responses],cacheRefreshAvailable:await page.getByRole('button',{name:'Обновить ленту',exact:true}).isEnabled()})
  page.off('response',listener)
  page.__stage8.results.push(...results)
  return results
}
