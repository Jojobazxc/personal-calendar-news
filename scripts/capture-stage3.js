// Run via Playwright MCP browser_run_code_unsafe(filename=...).
// Requires the isolated stage3 QA profile with the habits created by browser checks.
async (page) => {
  const results = []
  for (const screen of ['home', 'calendar', 'habits', 'create', 'schedule', 'edit', 'manage', 'archive']) {
    for (const [width, height] of [[1440, 900], [768, 1024], [390, 844]]) {
      for (const theme of ['light', 'dark']) {
        for (let attempt = 0; attempt < 4 && await page.getByRole('dialog').isVisible(); attempt++) await page.keyboard.press('Escape')
        await page.setViewportSize({ width, height })
        if (await page.locator('html').getAttribute('data-theme') !== theme) {
          await page.getByRole('button', { name: theme === 'dark' ? 'Включить тёмную тему' : 'Включить светлую тему', exact: true }).click()
        }
        if (['create', 'schedule'].includes(screen)) {
          await page.getByRole('button', { name: '＋ Добавить привычку', exact: true }).click()
          if (screen === 'schedule') {
            await page.getByLabel('Название', { exact: true }).fill('Утренняя зарядка')
            await page.getByLabel('В определённые дни', { exact: true }).check()
            for (const day of ['Вт', 'Чт', 'Сб', 'Вс']) await page.getByRole('button', { name: day, exact: true }).click()
          }
        }
        if (['edit', 'manage', 'archive'].includes(screen)) {
          await page.getByRole('button', { name: 'Управление', exact: true }).click()
          await page.getByRole('dialog').getByRole('listitem').filter({ hasText: 'Читать вдумчиво' }).waitFor()
          if (screen === 'edit') await page.getByRole('dialog').getByRole('listitem').filter({ hasText: 'Читать вдумчиво' }).getByRole('button', { name: 'Изменить', exact: true }).click()
          if (screen === 'archive') await page.getByRole('dialog').getByRole('listitem').filter({ hasText: 'Принимать витамины' }).getByRole('button', { name: 'В архив', exact: true }).click()
        }
        await page.evaluate(async () => { await document.fonts.ready; await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))) })
        const metrics = await page.evaluate(() => {
          const dialog = document.querySelector('dialog[open]')
          const calendar = document.querySelector('.calendar-tile').getBoundingClientRect()
          const habits = document.querySelector('.habits-tile').getBoundingClientRect()
          return {
            clientWidth: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth,
            dialogWidth: dialog?.clientWidth ?? null, dialogScrollWidth: dialog?.scrollWidth ?? null,
            calendarDayWidth: document.querySelector('.calendar-day').getBoundingClientRect().width,
            weekdayWidth: document.querySelector('.weekday-chip')?.getBoundingClientRect().width ?? null,
            sideBySide: Math.abs(calendar.top - habits.top) < 1,
            fonts: document.fonts.check('16px "Manrope Variable"') && document.fonts.check('16px "Lora Variable"'),
          }
        })
        if (metrics.scrollWidth > metrics.clientWidth || metrics.dialogScrollWidth > metrics.dialogWidth) throw new Error(`Overflow: ${screen}/${theme}/${width}`)
        if (width === 390 && metrics.sideBySide) throw new Error('Mobile layout did not stack')
        if (width === 1440 && !metrics.sideBySide) throw new Error('Desktop tiles are not adjacent')
        const path = `artifacts/stage3/screenshots/${screen}-${theme}-${width}x${height}.png`
        if (screen === 'calendar' || screen === 'habits') await page.locator(screen === 'calendar' ? '.calendar-tile' : '.habits-tile').screenshot({ path, scale: 'css' })
        else await page.screenshot({ path, fullPage: screen === 'home', scale: 'css' })
        results.push({ screen, theme, viewport: [width, height], ...metrics })
      }
    }
  }
  for (let attempt = 0; attempt < 4 && await page.getByRole('dialog').isVisible(); attempt++) await page.keyboard.press('Escape')
  return results
}
