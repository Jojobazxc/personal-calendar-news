// Compact QA capture: inspect six theme/viewport combinations, save only three changed views.
async page => {
  const metrics=[]
  for(const [width,height] of [[1440,900],[768,1024],[390,844]]){
    await page.setViewportSize({width,height})
    for(const theme of ['light','dark']){
      if(await page.locator('html').getAttribute('data-theme')!==theme)await page.locator('.theme-toggle').click()
      await page.locator('.news-tile').evaluate(el=>el.scrollIntoView({block:'start'}))
      await page.evaluate(async()=>{await document.fonts.ready})
      metrics.push(await page.evaluate(({width,height,theme})=>{
        const elements=[...document.querySelectorAll('.news-list > li')]
        const visual=elements.map(el=>({id:el.dataset.newsId,top:el.getBoundingClientRect().top,left:el.getBoundingClientRect().left})).sort((a,b)=>a.top-b.top||a.left-b.left)
        return {width,height,theme,clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
          visualOrderMatches:visual.map(el=>el.id).join()===elements.map(el=>el.dataset.newsId).join()}
      },{width,height,theme}))
      if(width===1440&&theme==='light')await page.screenshot({path:'artifacts/stage6.2/screenshots/feed-light-desktop.png'})
      if(width===390&&theme==='dark')await page.screenshot({path:'artifacts/stage6.2/screenshots/feed-dark-mobile.png'})
      if(width===768&&theme==='dark'){
        const card=page.locator('.news-list > li').filter({hasText:'Предлагаем вам новую тему'}).first()
        await card.locator('details').evaluate(el=>el.open=true)
        await card.evaluate(el=>el.scrollIntoView({block:'center'}))
        await page.screenshot({path:'artifacts/stage6.2/screenshots/exploration-dark-tablet.png'})
        await card.locator('details').evaluate(el=>el.open=false)
      }
    }
  }
  return metrics
}
