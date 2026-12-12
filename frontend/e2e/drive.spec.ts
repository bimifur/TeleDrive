import { test, expect } from "@playwright/test";
test("onboarding, file manager and recovery", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text().slice(0, 120));
  });
  page.on("dialog", (d) => d.accept());
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const next = () => button("Продолжить").click();
  await page.goto("/#access=browser-test");
  await page.locator("#phone").waitFor();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "../.cache/first.png" });
  await page.setViewportSize({ width: 380, height: 820 });
  await button("English").click();
  await expect(page.getByText("Connect Telegram")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    380,
  );
  await page.screenshot({ path: "../.cache/phone.png" });
  await button("Русский").click();
  await page.setViewportSize({ width: 1366, height: 845 });
  await page.locator("#api_id").fill("1234");
  await page.locator("#api_hash").fill("a".repeat(32));
  await page.locator("#phone").fill("+00000");
  await next();
  await page.locator("[name=code]").fill("123");
  await next();
  await page.locator("[name=password]").fill("test");
  await next();
  await button("Подключить").click();
  await button("Новая папка").click();
  await page.getByLabel("Name", { exact: true }).fill("Фотографии");
  await button("Сохранить").click();
  await page.getByText("Фотографии", { exact: true }).waitFor();
  await page
    .locator("input[type=file]")
    .first()
    .setInputFiles({
      name: "annual.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("TeleDrive test file"),
    });
  const file = page.getByText("annual.txt", { exact: true });
  await file.waitFor();
  await page.screenshot({ path: "../.cache/drive.png" });
  await file.dblclick();
  await expect(page.getByText("TeleDrive test file")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByPlaceholder("Поиск по диску").fill("ANNU");
  await expect(page.getByText("Фотографии", { exact: true })).toHaveCount(0);
  await file.click();
  await page.keyboard.press("F2");
  await page.getByLabel("Name", { exact: true }).fill("annual2.txt");
  await button("Сохранить").click();
  const renamed = page.getByText("annual2.txt", { exact: true });
  await renamed.click();
  await button("В корзину").click();
  await expect(renamed).toHaveCount(0);
  await button("Корзина").click();
  await renamed.click();
  await button("Восстановить").click();
  await expect(renamed).toHaveCount(0);
  await button("Настройки").click();
  await button("Восстановить из Telegram").click();
  await page.getByText("Готово", { exact: true }).waitFor();
  await button("Мои файлы").click();
  await renamed.waitFor();
  await page.reload();
  await renamed.waitFor();
  await renamed.click();
  await button("Изменить избранное").click();
  await expect(page.locator(".gold")).toHaveCount(1);
  await button("Избранное").first().click();
  await renamed.click();
  await button("Копировать").click();
  await button("Фотографии").click();
  await button("Выбрать эту папку").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Мои файлы").click();
  await page.getByText("Фотографии", { exact: true }).dblclick();
  await renamed.waitFor();
  await button("grid").click();
  await expect(page.locator(".grid .filename")).toHaveText("annual2.txt");
  await button("Настройки").click();
  await page.getByLabel("Theme").selectOption("dark");
  await page.setViewportSize({ width: 390, height: 810 });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.screenshot({
    path: "../.cache/settings.png",
    animations: "disabled",
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  expect(errors).toEqual([]);
});
