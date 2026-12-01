/** Client-side checks for the auth forms. Supabase validates again on the server. */

export const PASSWORD_MIN_LENGTH = 8;

// Deliberately loose: something@something.tld. Supabase does the real check.
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateRequired(value: string, message: string): string | undefined {
  return value.trim() ? undefined : message;
}

export function validateEmail(value: string): string | undefined {
  if (!value.trim()) return "Enter your email address.";
  if (!EMAIL_PATTERN.test(value.trim()))
    return "Enter a valid email address, like name@example.com.";
  return undefined;
}

export function validateNewPassword(value: string): string | undefined {
  if (!value) return "Choose a password.";
  if (value.length < PASSWORD_MIN_LENGTH) {
    return `Use at least ${PASSWORD_MIN_LENGTH} characters.`;
  }
  if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
    return "Use both letters and numbers.";
  }
  return undefined;
}
