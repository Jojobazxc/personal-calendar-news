// Run with Playwright MCP browser_run_code_unsafe(filename=...).
// Captures the current screen in six viewport/theme combinations.
async (page) => {
  const dialog = page.getByRole('dialog')
  const isDialog = await dialog.isVisible()
  const screen = isDialog ? 'logout' : await page.locator('.onboarding').count()
    ? 'onboarding' : await page.locator('.settings-page').count() ? 'settings' : 'home'
  const results = []
  for (const [width, height] of [[1440, 900], [768, 1024], [390, 844]]) {
    for (const theme of ['light', 'dark']) {
      if (isDialog && await dialog.isVisible()) await page.getByRole('button', { name: 'Остаться', exact: true }).click()
      await page.setViewportSize({ width, height })
      const actual = await page.locator('html').getAttribute('data-theme')
      if (actual !== theme) await page.getByRole('button', { name: theme === 'dark' ? 'Включить тёмную тему' : 'Включить светлую тему', exact: true }).click()
      if (isDialog) await page.getByRole('button', { name: 'Выйти из профиля', exact: true }).click()
      await page.evaluate(() => document.fonts.ready)
      const metrics = await page.evaluate(() => {
        const css = getComputedStyle(document.documentElement)
        function luminance(hex) {
          const values = hex.trim().slice(1).match(/../g).map(v => parseInt(v, 16) / 255)
            .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
          return values[0] * .2126 + values[1] * .7152 + values[2] * .0722
        }
        function contrast(first, second) {
          const a = luminance(css.getPropertyValue(first)), b = luminance(css.getPropertyValue(second))
          return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)
        }
        return {
          viewport: [innerWidth, innerHeight], clientWidth: document.documentElement.clientWidth,
          scrollWidth: document.documentElement.scrollWidth,
          textContrast: contrast('--color-text', '--color-bg'),
          mutedContrast: contrast('--color-muted', '--color-surface'),
          accentContrast: contrast('--color-accent', '--color-surface'),
          selectionContrast: contrast('--color-accent', '--color-selection'),
          fonts: document.fonts.check('16px "Manrope Variable"') && document.fonts.check('16px "Lora Variable"'),
          modalFocus: document.querySelector('dialog[open]') ? document.activeElement.textContent.trim() : null,
        }
      })
      if (metrics.scrollWidth > metrics.clientWidth) throw new Error(`Horizontal overflow: ${screen}/${theme}/${width}`)
      if ([metrics.textContrast, metrics.mutedContrast, metrics.accentContrast, metrics.selectionContrast].some(value => value < 4.5)) throw new Error('Insufficient text contrast')
      await page.screenshot({ path: `artifacts/screenshots/${screen}-${theme}-${width}x${height}.png`, fullPage: !isDialog, scale: 'css' })
      results.push({ screen, theme, ...metrics })
    }
  }
  return results
}
