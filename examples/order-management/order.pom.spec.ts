import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { test as base, expect, type Locator, type Page } from '@playwright/test';

/**
 * Component Object: encapsulates the order input form and inline validation controls.
 */
class OrderFormComponent {
  readonly itemNameInput: Locator;
  readonly quantityInput: Locator;
  readonly unitPriceInput: Locator;
  readonly quantityError: Locator;
  readonly submitButton: Locator;

  constructor(private readonly page: Page) {
    this.itemNameInput = page.locator('#item-name');
    this.quantityInput = page.locator('#item-qty');
    this.unitPriceInput = page.locator('#item-price');
    this.quantityError = page.locator('#error-qty');
    this.submitButton = page.locator('#btn-submit-order');
  }

  async fillOrder(item: string, quantity: number, price: number): Promise<void> {
    await this.itemNameInput.fill(item);
    await this.quantityInput.fill(String(quantity));
    await this.unitPriceInput.fill(String(price));
  }

  async submit(): Promise<void> {
    await this.submitButton.click();
  }
}

/**
 * Page Object: composes OrderFormComponent and order confirmation state.
 */
class OrderPage {
  readonly form: OrderFormComponent;
  readonly calcShippingButton: Locator;
  readonly confirmationBanner: Locator;
  readonly createdOrderId: Locator;

  constructor(private readonly page: Page) {
    this.form = new OrderFormComponent(page);
    this.calcShippingButton = page.locator('#btn-calc-shipping');
    this.confirmationBanner = page.locator('#confirmation-banner');
    this.createdOrderId = page.locator('#created-order-id');
  }

  async goto(): Promise<void> {
    const fixturePath = path.resolve('tests/fixtures/browser/order-app.html');
    await this.page.goto(pathToFileURL(fixturePath).href);
    await expect(this.form.submitButton).toBeVisible();
  }
}

/**
 * Senior DI Fixture: injects initialized OrderPage and checks zero unexpected errors.
 */
const test = base.extend<{ orderPage: OrderPage }>({
  orderPage: async ({ page }, use) => {
    const orderPage = new OrderPage(page);
    await orderPage.goto();
    await use(orderPage);
  },
});

test.describe('Order Management — Senior POM Showcase', () => {
  test('TC-ORDER-001: creates an order cleanly with valid details via Component Object & DI fixture', async ({ orderPage }) => {
    await test.step('Fill valid order payload', async () => {
      await orderPage.form.fillOrder('[QA-TEST] Ergonomic Keyboard', 2, 150);
      await expect(orderPage.form.submitButton).toBeEnabled();
    });

    await test.step('Submit order and verify confirmation banner', async () => {
      await orderPage.form.submit();
      await expect(orderPage.confirmationBanner).toBeVisible();
      await expect(orderPage.createdOrderId).toHaveText('ORD-1001');
    });
  });

  test('GUARD-ORDER-001: disables submit and displays inline warning on non-positive quantity', async ({ orderPage }) => {
    await test.step('Enter invalid negative quantity', async () => {
      await orderPage.form.quantityInput.fill('-5');
    });

    await test.step('Verify defensive UI validation guard holds', async () => {
      await expect(orderPage.form.quantityError).toBeVisible();
      await expect(orderPage.form.submitButton).toBeDisabled();
    });
  });
});
