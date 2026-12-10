// Playwright MCP: real QA profile, real cached RSS, no fixture responses.
async page => {
  await page.reload()
  await page.locator('.news-list > li').first().waitFor()
  const cars = page.locator('.news-list > li').filter({ has: page.getByText('Автомобили', { exact: true }) })
  for (const [index, name] of [[0, 'Интересно'], [1, 'Не интересно'], [2, 'Интересно']]) {
    const button = cars.nth(index).getByRole('button', { name, exact: true })
    if (await button.getAttribute('aria-pressed') !== 'true') {
      await Promise.all([page.waitForResponse(r => r.request().method() === 'PUT' && r.url().includes('/recommendations/reactions/')), button.click()])
      await page.getByText('Сохраняем ваши реакции…', { exact: true }).waitFor({ state: 'hidden' })
    }
  }
  const results = []
  const sizes = [[1440, 900], [768, 1024], [390, 844]]
  async function themeAndMetrics(width, height, theme) {
    await page.setViewportSize({ width, height })
    if (await page.locator('html').getAttribute('data-theme') !== theme) await page.locator('.theme-toggle').click()
    await page.evaluate(async () => { await document.fonts.ready; await new Promise(r => requestAnimationFrame(r)) })
    const metrics = await page.evaluate(() => {
      const css = getComputedStyle(document.documentElement)
      const luminance = key => {
        const rgb = css.getPropertyValue(key).trim().slice(1).match(/../g).map(v => parseInt(v, 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
        return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722
      }
      const contrast = key => { const a = luminance(key), b = luminance('--color-surface'); return +((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2) }
      return { width: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth,
        fonts: document.fonts.check('16px "Lora Variable"') && document.fonts.check('16px "Manrope Variable"'),
        accentContrast: contrast('--color-accent'), mutedContrast: contrast('--color-muted'),
        reactionButtons: [...document.querySelectorAll('.reaction-buttons button')].map(b => ({ width: b.getBoundingClientRect().width, height: b.getBoundingClientRect().height })),
        activeReactions: document.querySelectorAll('.reaction-buttons button[aria-pressed=true]').length,
        preferences: document.querySelectorAll('.preference-card').length,
      }
    })
    if (metrics.scrollWidth > metrics.width || !metrics.fonts || metrics.accentContrast < 4.5 || metrics.mutedContrast < 4.5 || metrics.reactionButtons.some(b => b.height < 44)) throw new Error(`Visual metrics failed ${width}/${theme}`)
    results.push({ viewport: [width, height], theme, ...metrics })
  }
  for (const [width, height] of sizes) for (const theme of ['light', 'dark']) {
    await themeAndMetrics(width, height, theme)
    const details = page.locator('.recommendation-explanation').first()
    if (await details.getAttribute('open') === null) await details.locator('summary').click()
    const suffix = `${theme}-${width}x${height}.png`
    await page.screenshot({ path: `artifacts/stage6/screenshots/home-${suffix}`, fullPage: true, scale: 'css' })
    await page.locator('.news-tile').screenshot({ path: `artifacts/stage6/screenshots/feed-${suffix}`, scale: 'css' })
    await details.screenshot({ path: `artifacts/stage6/screenshots/explanation-${suffix}`, scale: 'css' })
    await page.locator('.reaction-buttons').filter({ has: page.locator('button[aria-pressed=true]') }).first().screenshot({ path: `artifacts/stage6/screenshots/reactions-${suffix}`, scale: 'css' })
  }
  await page.getByRole('button', { name: /Мой профиль/ }).click()
  await page.getByRole('heading', { name: 'Адаптация новостей', exact: true }).waitFor()
  await page.locator('.preference-card').first().waitFor()
  for (const [width, height] of sizes) for (const theme of ['light', 'dark']) {
    await themeAndMetrics(width, height, theme)
    const suffix = `${theme}-${width}x${height}.png`
    await page.screenshot({ path: `artifacts/stage6/screenshots/settings-${suffix}`, fullPage: true, scale: 'css' })
    await page.locator('.personalization-panel').screenshot({ path: `artifacts/stage6/screenshots/preferences-${suffix}`, scale: 'css' })
    await page.getByRole('button', { name: 'Сбросить адаптацию', exact: true }).click()
    await page.locator('.adaptation-dialog').screenshot({ path: `artifacts/stage6/screenshots/reset-dialog-${suffix}`, scale: 'css' })
    await page.getByRole('button', { name: 'Отмена', exact: true }).click()
  }
  await page.getByRole('button', { name: /К моему дню/ }).click()
  return { screenshots: 42, metrics: results }
}
