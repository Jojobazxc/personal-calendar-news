// QA only. Three normal views plus one injected source-status view; no fake news.
async page => {
  const results=[]
  for(const [width,height] of [[1440,900],[768,1024],[390,844]]){
    await page.setViewportSize({width,height})
    for(const theme of ['light','dark']){
      if(await page.locator('html').getAttribute('data-theme')!==theme)await page.locator('.theme-toggle').click()
      await page.evaluate(async()=>{await document.fonts.ready;window.scrollTo(0,0)})
      results.push(await page.evaluate(({width,height,theme})=>{
        const calendar=document.querySelector('.calendar-tile').getBoundingClientRect()
        const greeting=document.querySelector('.greeting').getBoundingClientRect()
        const header=document.querySelector('.news-header').getBoundingClientRect()
        return {width,height,theme,greetingHeight:greeting.height,calendarBottom:calendar.bottom,
          headerHeight:header.height,overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,
          refreshButtons:document.querySelectorAll('.news-refresh').length}
      },{width,height,theme}))
      if(width===1440&&theme==='light')await page.screenshot({path:'artifacts/stage7/screenshots/home-light-desktop.png'})
      await page.locator('.news-header').evaluate(el=>el.scrollIntoView({block:'start'}))
      if(width===1440&&theme==='light')await page.screenshot({path:'artifacts/stage7/screenshots/news-light-desktop.png'})
      if(width===390&&theme==='dark')await page.screenshot({path:'artifacts/stage7/screenshots/news-dark-mobile.png'})
    }
  }
  await page.setViewportSize({width:768,height:1024})
  if(await page.locator('html').getAttribute('data-theme')!=='light')await page.locator('.theme-toggle').click()
  await page.route('**/api/v1/recommendations/status?*',async route=>{
    const response=await route.fetch(),data=await response.json()
    data.state.failed_sources=2;data.state.status='partial'
    await route.fulfill({response,json:data})
  })
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')))
  await page.getByText(/Не все источники обновились/).waitFor()
  await page.locator('.news-header').evaluate(el=>el.scrollIntoView({block:'start'}))
  await page.screenshot({path:'artifacts/stage7/screenshots/partial-light-tablet.png'})
  await page.unrouteAll({behavior:'ignoreErrors'})
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')))
  await page.getByText(/Не все источники обновились/).waitFor({state:'hidden'})
  return results
}
