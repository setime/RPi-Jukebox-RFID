export const MIN_SAMBA_PASSWORD_LENGTH = 8;
export const MAX_SAMBA_PASSWORD_LENGTH = 128;

// RFC 1123 label, lower case: matches the check in the root settings helper.
const HOSTNAME_PATTERN = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;

export const normalizeHostname = (value) => value.trim().toLowerCase();

export const isValidHostname = (value) => HOSTNAME_PATTERN.test(normalizeHostname(value));

export const isValidSambaPassword = (value) => (
  value.length >= MIN_SAMBA_PASSWORD_LENGTH
  && value.length <= MAX_SAMBA_PASSWORD_LENGTH
  && !/[\r\n\0]/.test(value)
);

export const MIN_HOTSPOT_PASSWORD_LENGTH = 8;
export const MAX_HOTSPOT_PASSWORD_LENGTH = 63;

// Same rules as the root settings helper: a Wi-Fi name is at most 32 bytes,
// a WPA passphrase is 8-63 printable ASCII characters.
const hasControlCharacter = value => [...value].some((char) => {
  const code = char.charCodeAt(0);
  return code < 32 || code === 127;
});

export const isValidHotspotSsid = (value) => (
  value.length > 0
  && new TextEncoder().encode(value).length <= 32
  && !hasControlCharacter(value)
  && value === value.trim()
);

export const isValidHotspotPassword = (value) => (
  value.length >= MIN_HOTSPOT_PASSWORD_LENGTH
  && value.length <= MAX_HOTSPOT_PASSWORD_LENGTH
  && /^[\x20-\x7e]+$/.test(value)
  && value === value.trim()
);
