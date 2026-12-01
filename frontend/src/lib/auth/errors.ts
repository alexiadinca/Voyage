/** Minimal shape of a Supabase `AuthError`, so this module stays free of SDK imports. */
export type AuthErrorLike = { code?: string; message?: string; status?: number };

const messages: Record<string, string> = {
  invalid_credentials: "The email or password is incorrect.",
  email_not_confirmed: "Please confirm your email address before logging in.",
  user_already_exists: "An account with this email already exists. Try logging in instead.",
  email_exists: "An account with this email already exists. Try logging in instead.",
  weak_password: "Choose a stronger password: at least 8 characters, mixing letters and numbers.",
  same_password: "Choose a password different from your current one.",
  reauthentication_needed:
    "For your security, log out and log in again before changing your password.",
  email_address_invalid: "Enter a valid email address.",
  validation_failed: "Check the details you entered and try again.",
  signup_disabled: "Registration is currently closed.",
  email_provider_disabled: "Email sign-in is currently unavailable.",
  over_email_send_rate_limit: "Too many emails were sent. Wait a few minutes and try again.",
  over_request_rate_limit: "Too many attempts. Wait a few minutes and try again.",
  same_password: "Choose a password you have not used before.",
  user_banned: "This account has been suspended.",
  otp_expired: "This link has expired. Request a new one.",
  flow_state_expired: "This link has expired. Request a new one.",
  flow_state_not_found: "This link is no longer valid. Request a new one.",
  bad_code_verifier: "Open the link in the same browser you registered with, or log in.",
};

export const GENERIC_AUTH_ERROR = "Something went wrong. Please try again.";
export const NETWORK_AUTH_ERROR = "We could not reach the server. Check your connection.";

/** Turns a Supabase Auth error into a short sentence the traveler can act on. */
export function authErrorMessage(error: AuthErrorLike | null | undefined): string {
  if (!error) return GENERIC_AUTH_ERROR;
  if (error.code && messages[error.code]) return messages[error.code];
  // Network failures surface as status 0 / AuthRetryableFetchError without a code.
  if (error.status === 0) return NETWORK_AUTH_ERROR;
  return GENERIC_AUTH_ERROR;
}
