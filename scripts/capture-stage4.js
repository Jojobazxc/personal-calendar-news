// Run via Playwright MCP. Captures the current closed/empty or revealed/result state.
async page => {
  const closed = await page.getByRole('button', { name: 'Выбрать карту 1', exact: true }).count() > 0
  const hasRoll = await page.locator('.die-face .pip').count() > 0
  const screens = [
    [`home-${closed ? 'closed' : 'revealed'}`, null],
    ['affirmation', '.tile-affirmation'], ['horoscope', '.tile-horoscope'],
    [`tarot-${closed ? 'closed' : 'revealed'}`, '.tile-tarot'],
    [`dice-${hasRoll ? 'result' : 'empty'}`, '.tile-dice'],
  ]
  const results = []
  for (const [width, height] of [[1440, 900], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height })
    for (const theme of ['light', 'dark']) {
      if (await page.locator('html').getAttribute('data-theme') !== theme) {
        await page.getByRole('button', { name: theme === 'dark' ? 'Включить тёмную тему' : 'Включить светлую тему', exact: true }).click()
      }
      await page.mouse.move(0, 0)
      await page.evaluate(async () => { await document.fonts.ready; await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))) })
      const metrics = await page.evaluate(() => {
        const css = getComputedStyle(document.documentElement)
        const luminance = hex => {
          const rgb = hex.trim().slice(1).match(/../g).map(v => parseInt(v, 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
          return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722
        }
        const contrast = (a, b) => { const first = luminance(css.getPropertyValue(a)), second = luminance(css.getPropertyValue(b)); return +((Math.max(first, second) + .05) / (Math.min(first, second) + .05)).toFixed(2) }
        return { clientWidth: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth,
          fonts: document.fonts.check('16px "Lora Variable"') && document.fonts.check('16px "Manrope Variable"'),
          accentContrast: contrast('--color-accent', '--color-surface'), mutedContrast: contrast('--color-muted', '--color-surface'),
          loadedIllustrations: [...document.querySelectorAll('.tarot-revealed img')].every(img => img.complete && img.naturalWidth > 0),
          cards: [...document.querySelectorAll('.tarot-back')].map(button => ({ width: button.getBoundingClientRect().width, height: button.getBoundingClientRect().height })),
        }
      })
      if (metrics.scrollWidth > metrics.clientWidth || !metrics.fonts || !metrics.loadedIllustrations) throw new Error(`Visual check failed at ${width}/${theme}`)
      if (metrics.accentContrast < 4.5 || metrics.mutedContrast < 4.5) throw new Error('Insufficient contrast')
      for (const [screen, selector] of screens) {
        const path = `artifacts/stage4/screenshots/${screen}-${theme}-${width}x${height}.png`
        if (selector) await page.locator(selector).screenshot({ path, scale: 'css' })
        else await page.screenshot({ path, fullPage: true, scale: 'css' })
      }
      results.push({ state: closed ? 'closed' : 'revealed', theme, viewport: [width, height], ...metrics })
    }
  }
  return results
}
