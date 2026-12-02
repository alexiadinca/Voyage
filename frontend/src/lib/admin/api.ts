import { API_BASE_URL } from "@/lib/api";
import type {
  AdminUserDetail,
  AdminUserListResponse,
  UpdateAdminStatusResponse,
} from "@/types/admin";

export class AdminApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { message?: unknown };
    if (typeof body.message === "string" && body.message.trim()) {
      return body.message;
    }
  } catch {
    // Fall back to a generic message if the response body is not JSON.
  }
  return "Something went wrong while contacting the admin service. Please try again.";
}

async function requestAdmin<T>(
  path: string,
  accessToken: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${accessToken}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new AdminApiError(message, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function fetchAdminUsers(accessToken: string): Promise<AdminUserListResponse> {
  return requestAdmin<AdminUserListResponse>("/admin/users", accessToken);
}

export function fetchAdminUserDetail(
  accessToken: string,
  userId: string,
): Promise<AdminUserDetail> {
  return requestAdmin<AdminUserDetail>(`/admin/users/${encodeURIComponent(userId)}`, accessToken);
}

export function updateUserAdminStatus(
  accessToken: string,
  userId: string,
  isAdmin: boolean,
): Promise<UpdateAdminStatusResponse> {
  return requestAdmin<UpdateAdminStatusResponse>(
    `/admin/users/${encodeURIComponent(userId)}/admin`,
    accessToken,
    {
      method: "PUT",
      body: JSON.stringify({ is_admin: isAdmin }),
    },
  );
}

export function deleteAdminUser(accessToken: string, userId: string): Promise<void> {
  return requestAdmin<void>(`/admin/users/${encodeURIComponent(userId)}`, accessToken, {
    method: "DELETE",
  });
}
