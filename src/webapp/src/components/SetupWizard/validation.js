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
