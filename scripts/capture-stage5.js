// Execute through Playwright MCP against the isolated journal-stage5 context.
async page => {
  await page.reload()
  await page.locator('.news-list a').first().waitFor()
  const results = []
  for (const [width, height] of [[1440, 900], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height })
    for (const theme of ['light', 'dark']) {
      if (await page.locator('html').getAttribute('data-theme') !== theme) {
        await page.locator('.theme-toggle').click()
      }
      await page.evaluate(async () => { await document.fonts.ready; await new Promise(resolve => requestAnimationFrame(resolve)) })
      const metrics = await page.evaluate(() => {
        const css = getComputedStyle(document.documentElement)
        const luminance = hex => {
          const rgb = hex.trim().slice(1).match(/../g).map(v => parseInt(v, 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
          return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722
        }
        const contrast = (a, b) => { const x = luminance(css.getPropertyValue(a)), y = luminance(css.getPropertyValue(b)); return +((Math.max(x, y) + .05) / (Math.min(x, y) + .05)).toFixed(2) }
        return { clientWidth: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth,
          fonts: document.fonts.check('16px "Lora Variable"') && document.fonts.check('16px "Manrope Variable"'),
          textContrast: contrast('--color-text', '--color-surface'), accentContrast: contrast('--color-accent', '--color-surface'), mutedContrast: contrast('--color-muted', '--color-surface'),
          buttons: [...document.querySelectorAll('.news-tile button')].map(b => ({ width: b.getBoundingClientRect().width, height: b.getBoundingClientRect().height })),
          items: document.querySelectorAll('.news-list li').length,
        }
      })
      if (metrics.scrollWidth > metrics.clientWidth || !metrics.fonts || metrics.mutedContrast < 4.5 || metrics.accentContrast < 4.5) throw new Error(`Visual check failed: ${width}/${theme}`)
      await page.screenshot({ path: `artifacts/stage5/screenshots/home-${theme}-${width}x${height}.png`, fullPage: true, scale: 'css' })
      await page.locator('.news-tile').screenshot({ path: `artifacts/stage5/screenshots/news-${theme}-${width}x${height}.png`, scale: 'css' })
      results.push({ theme, width, height, ...metrics })
    }
  }
  return results
}
