import { expect, type Page, test } from "@playwright/test";

// Created by DEMO=1. Demo values, public in the README.
const MANAGER = { username: "gerant", password: "pourboire" };

// The simulator answers in 2 to 5 s and loses 5 % of its webhooks, each
// retried 2, 4, 8 then 16 s later. 45 s covers four lost in a row.
const SETTLE_MS = 45_000;

/** The test cards, as the tip page labels them. */
enum Card {
  Accepted = "Acceptée",
  Refused = "Refusée",
}

/** Pays the amount chosen on the tip page, as a customer does. */
async function pay(page: Page, card: Card) {
  await page.getByRole("radio", { name: card }).check();
  await page.getByRole("button", { name: /^Payer/ }).click();
  await expect(page).toHaveURL(/\/tips\/.+/);
}

test("an accepted tip reaches the manager", async ({ page }) => {
  // An amount no demo tip has, typed the French way.
  await page.goto("/");
  await page.getByRole("radio", { name: "Autre montant" }).check();
  await page.getByLabel("Montant en euros").fill("19,99");
  await pay(page, Card.Accepted);

  await expect(page.getByRole("heading", { name: "Merci !" })).toBeVisible({ timeout: SETTLE_MS });
  await expect(page.getByText(/19,99\s€/)).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Identifiant").fill(MANAGER.username);
  await page.getByLabel("Mot de passe").fill(MANAGER.password);
  await page.getByRole("button", { name: "Se connecter" }).click();

  // Newest first: on a reused stack, an older run's tip comes after this one.
  const row = page.getByRole("row").filter({ hasText: /19,99\s€/ }).first();
  await expect(row).toContainText("Confirmé");
});

test("a refused card charges nothing", async ({ page }) => {
  await page.goto("/");
  await pay(page, Card.Refused);

  await expect(page.getByRole("heading", { name: "Paiement refusé" })).toBeVisible({
    timeout: SETTLE_MS,
  });
  await expect(page.getByText("Rien n'a été débité.")).toBeVisible();
});
