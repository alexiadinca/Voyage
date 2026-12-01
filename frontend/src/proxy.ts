import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import { withNext } from "@/lib/auth/redirect";
import { isProtectedPath } from "@/lib/auth/routes";
import { isSupabaseConfigured } from "@/lib/session/session-user";

/**
 * Keeps the Supabase session cookies fresh on every page request, so Server Components
 * and Route Handlers always see a valid access token, and sends signed-out visitors of
 * signed-in pages (see `src/lib/auth/routes.ts`) to Log in.
 */
export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  let authHeaders: Record<string, string> = {};
  if (!isSupabaseConfigured()) return response;

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet, headers) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            response.cookies.set(name, value, options),
          );
          authHeaders = headers ?? {};
          Object.entries(authHeaders).forEach(([key, value]) => response.headers.set(key, value));
        },
      },
    },
  );

  // Validates the token and refreshes it when it is about to expire. Do not remove.
  const { data } = await supabase.auth.getClaims();

  const { pathname, search } = request.nextUrl;
  if (data?.claims || !isProtectedPath(pathname)) return response;

  const login = new URL(withNext("/login", `${pathname}${search}`), request.url);
  const redirect = NextResponse.redirect(login);
  // Keep any session cookies Supabase just cleared or refreshed.
  response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
  Object.entries(authHeaders).forEach(([key, value]) => redirect.headers.set(key, value));
  return redirect;
}

export const config = {
  // Every page and route handler, except static files and images.
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|icon.svg|apple-icon.png|.*\\.(?:svg|png|jpg|jpeg|gif|webp|avif|ico)$).*)",
  ],
};
