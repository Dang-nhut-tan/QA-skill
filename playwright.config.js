// @ts-check
import { defineConfig, devices } from '@playwright/test';

/**
 * Standard Senior Playwright CLI configuration for QA Agent System.
 * - Zero local retries (exposes flaky tests immediately); CI retries = 2.
 * - Trace retained on failure for instant post-mortem debugging.
 * - Includes ready-to-enable `auth.setup.ts` storageState pattern for client apps.
 */
export default defineConfig({
  testDir: './tests',
  testMatch: /.*\.spec\.(js|ts)/,
  testIgnore: ['**/node_modules/**'],
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 2 : undefined,
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: 'playwright-report' }],
  ],
  use: {
    baseURL: process.env.BASE_URL || 'http://localhost:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    // Enable in client apps with authentication (keep trace/video off to avoid recording credentials):
    // { name: 'setup', testMatch: /.*\.setup\.ts/, use: { trace: 'off', video: 'off' } },
    {
      name: 'chromium-desktop',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1920, height: 1080 },
        // storageState: 'playwright/.auth/user.json',
      },
      // dependencies: ['setup'],
    },
    // Enable for responsive C3 multi-viewport coverage in client apps:
    // {
    //   name: 'mobile-chrome',
    //   use: { ...devices['Pixel 5'] },
    //   dependencies: ['setup'],
    // },
  ],
});
