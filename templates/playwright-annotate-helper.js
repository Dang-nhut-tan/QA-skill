// @ts-check
import fs from 'node:fs';
import path from 'node:path';

export const STEP_COLORS = {
  step1: '#dc2626',
  step2: '#b45309',
  info: '#1d4ed8',
};

const OVERLAY_ID = '__qa-annotation-overlay';

/**
 * Remove any temporary QA annotation overlay mounted on the current page.
 * @param {import('@playwright/test').Page} page
 */
export async function removeAnnotationOverlay(page) {
  await page.evaluate((overlayId) => {
    const existing = document.getElementById(overlayId);
    if (existing) {
      existing.remove();
    }
  }, OVERLAY_ID);
}

/**
 * Highlight a target Playwright Locator with a crisp bounding frame and badge,
 * capture a settled PNG screenshot, and always clean up the overlay afterward.
 *
 * @param {import('@playwright/test').Page} page
 * @param {import('@playwright/test').Locator} locator
 * @param {string} outputPath
 * @param {{ label?: string, step?: number, color?: string, padding?: number, fullPage?: boolean, placement?: 'auto' | 'top' | 'bottom' | 'right' }} [options]
 * @returns {Promise<string>} Resolved screenshot path
 */
export async function captureAnnotatedScreenshot(page, locator, outputPath, options = {}) {
  const stepNum = typeof options.step === 'number' ? options.step : 1;
  const color = options.color || (stepNum >= 2 ? STEP_COLORS.step2 : STEP_COLORS.step1);
  const padding = typeof options.padding === 'number' ? options.padding : 6;
  const fullPage = Boolean(options.fullPage);
  const placement = options.placement || 'auto';
  const label = options.label || '';

  await locator.waitFor({ state: 'visible' });
  await locator.scrollIntoViewIfNeeded();

  const box = await locator.boundingBox();
  if (!box) {
    throw new Error('captureAnnotatedScreenshot: target locator has no visible boundingBox.');
  }

  const resolvedPath = path.resolve(outputPath);
  fs.mkdirSync(path.dirname(resolvedPath), { recursive: true });

  await page.evaluate(
    ({ overlayId, rect, borderColor, pad, calloutText, badgePlacement, isFullPage }) => {
      const prev = document.getElementById(overlayId);
      if (prev) {
        prev.remove();
      }

      const offsetX = isFullPage ? window.scrollX : 0;
      const offsetY = isFullPage ? window.scrollY : 0;
      const posMode = isFullPage ? 'absolute' : 'fixed';
      const maxW = isFullPage ? document.documentElement.scrollWidth : window.innerWidth;
      const maxH = isFullPage ? document.documentElement.scrollHeight : window.innerHeight;

      const root = document.createElement('div');
      root.id = overlayId;
      root.style.position = posMode;
      root.style.left = '0';
      root.style.top = '0';
      if (isFullPage) {
        root.style.width = `${maxW}px`;
        root.style.height = `${maxH}px`;
      } else {
        root.style.inset = '0';
      }
      root.style.pointerEvents = 'none';
      root.style.zIndex = '2147483647';

      const frameLeft = Math.max(0, rect.x + offsetX - pad);
      const frameTop = Math.max(0, rect.y + offsetY - pad);

      const frame = document.createElement('div');
      frame.style.position = posMode;
      frame.style.left = `${frameLeft}px`;
      frame.style.top = `${frameTop}px`;
      frame.style.width = `${rect.width + pad * 2}px`;
      frame.style.height = `${rect.height + pad * 2}px`;
      frame.style.border = `3px solid ${borderColor}`;
      frame.style.borderRadius = '8px';
      frame.style.boxShadow = '0 4px 16px rgba(15, 23, 42, 0.18)';
      frame.style.boxSizing = 'border-box';
      root.appendChild(frame);

      let badge = null;
      let rawBadgeLeft = 0;
      let rawBadgeTop = 0;
      if (calloutText) {
        badge = document.createElement('div');
        badge.textContent = calloutText;
        badge.style.position = posMode;
        if (badgePlacement === 'right') {
          rawBadgeLeft = rect.x + offsetX + rect.width + pad + 10;
          rawBadgeTop = Math.max(4, rect.y + offsetY + Math.max(0, (rect.height - 26) / 2));
        } else {
          rawBadgeLeft = Math.max(8, frameLeft);
          const placeBelow = badgePlacement === 'bottom' || (badgePlacement === 'auto' && rect.y + offsetY < 42);
          rawBadgeTop = placeBelow
            ? rect.y + offsetY + rect.height + pad + 6
            : Math.max(4, frameTop - 32);
        }
        badge.style.left = `${rawBadgeLeft}px`;
        badge.style.top = `${rawBadgeTop}px`;
        badge.style.backgroundColor = borderColor;
        badge.style.color = '#ffffff';
        badge.style.fontFamily = 'system-ui, -apple-system, Segoe UI, sans-serif';
        badge.style.fontSize = '13px';
        badge.style.fontWeight = '600';
        badge.style.lineHeight = '1.2';
        badge.style.padding = '5px 10px';
        badge.style.borderRadius = '6px';
        badge.style.boxShadow = '0 2px 8px rgba(15, 23, 42, 0.25)';
        badge.style.whiteSpace = 'nowrap';
        root.appendChild(badge);
      }

      document.body.appendChild(root);

      if (badge) {
        const clampedLeft = Math.max(4, Math.min(rawBadgeLeft, Math.max(4, maxW - badge.offsetWidth - 8)));
        const clampedTop = Math.max(4, Math.min(rawBadgeTop, Math.max(4, maxH - badge.offsetHeight - 8)));
        badge.style.left = `${clampedLeft}px`;
        badge.style.top = `${clampedTop}px`;
      }
    },
    {
      overlayId: OVERLAY_ID,
      rect: box,
      borderColor: color,
      pad: padding,
      calloutText: label,
      badgePlacement: placement,
      isFullPage: fullPage,
    },
  );

  try {
    await page.screenshot({ path: resolvedPath, fullPage });
  } finally {
    await removeAnnotationOverlay(page);
  }

  return resolvedPath;
}
