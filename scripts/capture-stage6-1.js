// Playwright MCP in the dedicated journal-stage6-1 QA context.
async page => {
  await page.reload()
  await page.locator('.news-list > li').first().waitFor()
  const results = []
  for (const [width, height] of [[1440,900],[768,1024],[390,844]]) {
    await page.setViewportSize({width,height})
    for (const theme of ['light','dark']) {
      if (await page.locator('html').getAttribute('data-theme') !== theme) await page.locator('.theme-toggle').click()
      await page.evaluate(async()=>{await document.fonts.ready;window.scrollTo(0,0)})
      const suffix=`${theme}-${width}x${height}.png`
      await page.screenshot({path:`artifacts/stage6.1/screenshots/home-${suffix}`})
      await page.locator('.news-tile').evaluate(el=>el.scrollIntoView({block:'start'}))
      await page.screenshot({path:`artifacts/stage6.1/screenshots/feed-${suffix}`})
      const metrics = await page.evaluate(()=>{
        const cards=[...document.querySelectorAll('.news-list > li')].map(el=>({id:el.dataset.newsId,top:el.getBoundingClientRect().top,left:el.getBoundingClientRect().left}))
        const visual=[...cards].sort((a,b)=>a.top-b.top||a.left-b.left)
        return {clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
          visualMatchesDom:cards.map(x=>x.id).join()===visual.map(x=>x.id).join(),
          buttonHeight:document.querySelector('.reaction-buttons button').getBoundingClientRect().height}
      })
      const details = page.locator('.recommendation-explanation').first()
      await details.evaluate(el=>el.open=true)
      await details.evaluate(el=>el.scrollIntoView({block:'center'}))
      await page.screenshot({path:`artifacts/stage6.1/screenshots/explanation-${suffix}`})
      await details.evaluate(el=>el.open=false)
      await page.getByRole('button',{name:'Настроить адаптацию новостей ↗',exact:true}).click()
      await page.locator('.personalization-summary').waitFor()
      await page.locator('.personalization-panel').evaluate(el=>el.scrollIntoView({block:'start'}))
      await page.screenshot({path:`artifacts/stage6.1/screenshots/personalization-${suffix}`})
      const preferences=await page.locator('.preference-card').count()
      const text=await page.locator('.personalization-panel').innerText()
      await page.getByRole('button',{name:'Сбросить адаптацию',exact:true}).click()
      await page.locator('.adaptation-dialog').waitFor()
      await page.screenshot({path:`artifacts/stage6.1/screenshots/reset-${suffix}`})
      await page.getByRole('button',{name:'Отмена',exact:true}).click()
      results.push({width,height,theme,...metrics,preferences,noTechnicalMetrics:!(/Базовый вес|Предпочтение|Итоговое предпочтение/.test(text))})
      await page.getByRole('button',{name:'Личный календарь и новости',exact:true}).click()
      await page.locator('.news-list > li').first().waitFor()
    }
  }
  return results
}
