const CSRF_HEADER = "X-Requested-With";
const CSRF_VALUE = "hospai";

export class ApiError extends Error {
  constructor(status, code, message, details = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    headers.set(CSRF_HEADER, CSRF_VALUE);
  }
  let body = options.body;
  if (body !== undefined && body !== null && !(body instanceof FormData) && typeof body !== "string") {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }

  const response = await fetch(path, {
    method,
    headers,
    body,
    credentials: "same-origin",
  });

  if (response.status === 401 && !options.skipAuthRedirect) {
    window.location.assign("/login.html");
    throw new ApiError(401, "NOT_AUTHENTICATED", "Session expired. Redirecting to sign in.");
  }

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : null;

  if (!response.ok) {
    const code = data?.error?.code || `HTTP_${response.status}`;
    const message = data?.error?.message || `Request failed (${response.status})`;
    throw new ApiError(response.status, code, message, data?.error || {});
  }

  return data;
}
