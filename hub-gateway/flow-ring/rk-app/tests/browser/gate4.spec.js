const { test, expect } = require("@playwright/test");

const READY_STATUS = {
  connected: true,
  paired: true,
  transport: "ble",
  device_id: "FLOW-RING-BROWSER-TEST",
  firmware_version: "0.1.0",
  gesture_profile_version: 5,
  battery_pct: 81,
  bank: "performance",
  ring_audio_ready: true,
  missing_effects: [],
  last_gesture: "flick_up",
  last_audio_key: "air_horn",
  last_event_at_ms: 1788253000311,
  last_error: null,
};

function json(route, payload, status = 200) {
  return route.fulfill({
    status,
    contentType: "application/json; charset=utf-8",
    body: JSON.stringify(payload),
  });
}

async function mockStatus(page, statusProvider) {
  await page.route("**/api/ring/status", (route) => {
    const status = statusProvider();
    if (status instanceof Error) {
      return json(route, { detail: status.message }, 503);
    }
    return json(route, status);
  });
}

test("offline state is explicit and retry recovers the status card", async ({ page }) => {
  let offline = true;
  await mockStatus(page, () => (
    offline ? new Error("edge_agent_unreachable") : READY_STATUS
  ));

  await page.goto("/");
  await expect(page.locator("#connection-label")).toHaveText("RK 服务离线");
  await expect(page.locator("#error-title")).toHaveText("无法读取戒指状态");
  await expect(page.locator("#error-detail")).toHaveText("Edge Agent 暂时无法连接");
  await expect(page.locator("#retry-button")).toBeVisible();

  offline = false;
  await page.locator("#retry-button").click();
  await expect(page.locator("#connection-label")).toHaveText("戒指已连接");
  await expect(page.locator("#paired-badge")).toHaveText("已安全配对");
  await expect(page.locator("#error-banner")).toBeHidden();
});

test("bank selection exposes saving and success states", async ({ page }) => {
  let bank = "performance";
  await mockStatus(page, () => ({ ...READY_STATUS, bank }));
  await page.route("**/api/ring/bank", async (route) => {
    const request = route.request().postDataJSON();
    await new Promise((resolve) => setTimeout(resolve, 350));
    bank = request.bank;
    return json(route, { bank, ring_audio_ready: true });
  });

  await page.goto("/");
  await expect(page.locator('[data-bank="performance"]')).toHaveAttribute("aria-checked", "true");

  await page.locator('[data-bank="dj"]').click();
  await expect(page.locator("#save-state")).toHaveText("保存中…");
  await expect(page.locator('[data-bank="performance"]')).toBeDisabled();
  await expect(page.locator('[data-bank="dj"]')).toHaveAttribute("aria-checked", "true");

  await expect(page.locator("#save-state")).toHaveText("保存成功");
  await expect(page.locator('[data-bank="dj"]')).toBeEnabled();
  await expect(page.locator("#toast")).toContainText("已切换为DJ 音效");
  expect(bank).toBe("dj");
});

test("failed bank save rolls the selector back to the server value", async ({ page }) => {
  const serverBank = "performance";
  await mockStatus(page, () => ({ ...READY_STATUS, bank: serverBank }));
  await page.route("**/api/ring/bank", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 250));
    return json(route, { detail: "gateway_error" }, 503);
  });

  await page.goto("/");
  await page.locator('[data-bank="dj"]').click();
  await expect(page.locator("#save-state")).toHaveText("保存中…");
  await expect(page.locator('[data-bank="dj"]')).toHaveAttribute("aria-checked", "true");

  await expect(page.locator("#save-state")).toHaveText("保存失败");
  await expect(page.locator('[data-bank="performance"]')).toHaveAttribute("aria-checked", "true");
  await expect(page.locator('[data-bank="dj"]')).toHaveAttribute("aria-checked", "false");
  await expect(page.locator("#toast")).toContainText("保存失败：Ring Gateway 内部错误");
});

