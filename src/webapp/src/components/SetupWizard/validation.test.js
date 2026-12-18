import { expect, test } from 'vitest';

import { isValidHostname, isValidSambaPassword, normalizeHostname } from './validation';

test('accepts ordinary host names and normalizes case and whitespace', () => {
  expect(isValidHostname('phoniebox')).toBe(true);
  expect(isValidHostname('  Kids-Room-2 ')).toBe(true);
  expect(isValidHostname('a')).toBe(true);
  expect(normalizeHostname('  Kids-Room ')).toBe('kids-room');
});

test.each([
  '', '-box', 'box-', 'my box', 'box.local', 'bo_x', 'bö', 'a'.repeat(64), 'x;id',
])('rejects invalid host name %j', (name) => {
  expect(isValidHostname(name)).toBe(false);
});

test('Samba password needs 8 to 128 characters and no line breaks', () => {
  expect(isValidSambaPassword('1234567')).toBe(false);
  expect(isValidSambaPassword('12345678')).toBe(true);
  expect(isValidSambaPassword('a'.repeat(128))).toBe(true);
  expect(isValidSambaPassword('a'.repeat(129))).toBe(false);
  expect(isValidSambaPassword('12345678\nextra')).toBe(false);
});
