// Explicit fault injection: real news stay real; only status/error responses are simulated.
async page => {
  const results=[]
  let mode='partial'
  const adjust = data => {
    data.state.failed_sources=mode==='partial'?2:data.state.source_count
    data.state.can_refresh=false;data.state.updating=false
    data.state.status=mode==='empty'?'empty':mode==='unavailable'?'unavailable':'partial'
    if(mode==='empty'||mode==='unavailable'){
      data.state.total=0;data.state.failed_sources=mode==='empty'?0:data.state.source_count
      data.allowed_ids=[];data.items=[];data.next_cursor=null;data.through=0
    }
    return data
  }
  await page.route('**/api/v1/recommendations/status?*',async route=>{const response=await route.fetch();await route.fulfill({response,json:adjust(await response.json())})})
  await page.route('**/api/v1/news/status',async route=>{const response=await route.fetch();const data=await response.json();data.can_refresh=false;data.updating=false;await route.fulfill({response,json:data})})
  try{
    await page.evaluate(()=>dispatchEvent(new Event('focus')))
    await page.getByText(/Не все источники обновились/).waitFor()
    results.push({partial:true,realCards:await page.locator('.news-list > li').count()})
    mode='cached'
    await page.evaluate(()=>dispatchEvent(new Event('focus')))
    await page.getByText(/Показываем ранее полученные новости/).waitFor()
    results.push({allSourcesUnavailableWithCache:true})
    await page.route('**/api/v1/recommendations/feed?*',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{message:'Временно не удалось обновить ленту'}})}))
    const before=await page.locator('.news-list > li').count()
    await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
    await page.locator('.news-overlay').waitFor({state:'hidden'})
    await page.getByText('Сервер временно недоступен. Попробуйте ещё раз чуть позже.',{exact:true}).waitFor()
    results.push({serverError:{buttonEnabled:await page.getByRole('button',{name:'Обновить ленту',exact:true}).isEnabled(),retainedCards:await page.locator('.news-list > li').count()===before}})
    await page.unroute('**/api/v1/recommendations/feed?*')
    await page.route('**/api/v1/recommendations/feed?*',async route=>{const response=await route.fetch();await route.fulfill({response,json:adjust(await response.json())})})
    mode='unavailable'
    await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
    await page.locator('.news-overlay').waitFor({state:'hidden'})
    await page.getByText('Новости недоступны',{exact:true}).waitFor()
    results.push({unavailableWithoutCache:true,cards:await page.locator('.news-list > li').count()})
    mode='empty'
    await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
    await page.locator('.news-overlay').waitFor({state:'hidden'})
    await page.getByText('Пока нет свежих новостей',{exact:true}).waitFor()
    results.push({emptyButSuccessful:true})
  }finally{await page.unrouteAll({behavior:'ignoreErrors'})}
  await page.getByRole('button',{name:'Обновить ленту',exact:true}).click()
  await page.locator('.news-overlay').waitFor({state:'hidden'})
  await page.locator('.news-list > li').first().waitFor()
  results.push({realNewsRecovered:true})
  return results
}
