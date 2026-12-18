import { describe, expect, test } from 'vitest';

import {
  isValidHostname,
  isValidHotspotPassword,
  isValidHotspotSsid,
  isValidSambaPassword,
  normalizeHostname,
} from './validation';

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

describe('hotspot validation', () => {
  test('accepts a Wi-Fi name of 1 to 32 bytes without control characters or edge spaces', () => {
    expect(isValidHotspotSsid('Phoniebox')).toBe(true);
    expect(isValidHotspotSsid('Kinderzimmer Box')).toBe(true);
    expect(isValidHotspotSsid('')).toBe(false);
    expect(isValidHotspotSsid('a'.repeat(33))).toBe(false);
    // Umlauts take two bytes each, so 17 of them exceed 32 bytes.
    expect(isValidHotspotSsid('ä'.repeat(17))).toBe(false);
    expect(isValidHotspotSsid('line\nbreak')).toBe(false);
    expect(isValidHotspotSsid(' padded ')).toBe(false);
  });

  test('accepts a WPA passphrase of 8 to 63 printable ASCII characters', () => {
    expect(isValidHotspotPassword('12345678')).toBe(true);
    expect(isValidHotspotPassword('a b-c_d!e')).toBe(true);
    expect(isValidHotspotPassword('1234567')).toBe(false);
    expect(isValidHotspotPassword('a'.repeat(64))).toBe(false);
    expect(isValidHotspotPassword('passwörd123')).toBe(false);
    expect(isValidHotspotPassword(' leading-space')).toBe(false);
    expect(isValidHotspotPassword('new\nline-pass')).toBe(false);
  });
});
