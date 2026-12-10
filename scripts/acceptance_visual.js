// Final visual checks through Playwright MCP; no generated news content.
async page => {
  const checks=[]
  for(const [width,height] of [[1440,900],[768,1024],[390,844]]){
    await page.setViewportSize({width,height})
    for(const theme of ['light','dark']){
      if(await page.locator('html').getAttribute('data-theme')!==theme)await page.locator('.theme-toggle').click()
      await page.evaluate(async()=>{await document.fonts.ready;window.scrollTo(0,0)})
      checks.push(await page.evaluate(({width,height,theme})=>({width,height,theme,
        overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,
        calendarBottom:document.querySelector('.calendar-tile').getBoundingClientRect().bottom,
        greetingHeight:document.querySelector('.greeting').getBoundingClientRect().height,
        refreshButtons:document.querySelectorAll('.news-refresh').length,
        visualOrder:[...document.querySelectorAll('.news-list > li')].every((el,i,els)=>{
          if(!i)return true;const a=els[i-1].getBoundingClientRect(),b=el.getBoundingClientRect();
          return b.top>a.top||Math.abs(b.top-a.top)<1&&b.left>a.left
        })}),{width,height,theme}))
      if(width===1440)await page.screenshot({path:`docs/screenshots/home-${theme}.png`,fullPage:true})
      if(width===390&&theme==='light')await page.screenshot({path:'docs/screenshots/mobile-home.png'})
      await page.locator('.news-tile').evaluate(el=>el.scrollIntoView({block:'start'}))
      if(width===1440&&theme==='light')await page.screenshot({path:'docs/screenshots/personal-news.png'})
      if(width===390&&theme==='dark')await page.screenshot({path:'docs/screenshots/mobile-news-dark.png'})
    }
  }
  await page.setViewportSize({width:1440,height:900})
  if(await page.locator('html').getAttribute('data-theme')!=='light')await page.locator('.theme-toggle').click()
  await page.locator('.tile-affirmation').evaluate(el=>el.scrollIntoView({block:'start'}))
  await page.screenshot({path:'docs/screenshots/entertainment.png'})
  return checks
}
