const configuredApiUrl =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const apiUrl = /^https?:\/\//i.test(configuredApiUrl)
  ? configuredApiUrl
  : `https://${configuredApiUrl}`;

const TOKEN_KEY = "lecture-companion-token";
const DISPLAY_NAME_KEY = "lecture-companion-display-name";
const ACCOUNT_NAME_KEY = "lecture-companion-account-name-key";

export function getAuthToken() {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function getDisplayName() {
  return window.sessionStorage.getItem(DISPLAY_NAME_KEY);
}

export function setDisplayName(name) {
  window.sessionStorage.setItem(DISPLAY_NAME_KEY, name);
  const accountKey = window.sessionStorage.getItem(ACCOUNT_NAME_KEY);
  if (accountKey) window.localStorage.setItem(accountKey, name);
}

export function setAuthToken(token, { email, isRegistering }) {
  const accountKey = `lecture-companion-name:${email.trim().toLowerCase()}`;
  const savedName = window.localStorage.getItem(accountKey);

  window.sessionStorage.setItem(TOKEN_KEY, token);
  window.sessionStorage.setItem(ACCOUNT_NAME_KEY, accountKey);
  window.sessionStorage.removeItem(DISPLAY_NAME_KEY);

  if (isRegistering) {
    window.sessionStorage.setItem(DISPLAY_NAME_KEY, "");
  } else if (savedName) {
    window.sessionStorage.setItem(DISPLAY_NAME_KEY, savedName);
  }
}

export function clearAuthToken() {
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(DISPLAY_NAME_KEY);
  window.sessionStorage.removeItem(ACCOUNT_NAME_KEY);
}

export async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getAuthToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(url, { ...options, headers });
  if (
    response.status === 401 &&
    typeof window !== "undefined" &&
    window.location.pathname !== "/login"
  ) {
    clearAuthToken();
    window.location.assign("/login");
  }
  return response;
}
