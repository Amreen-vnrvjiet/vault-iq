import { redirect } from "next/navigation";

/**
 * Root entry point. Redirects to /login; role-based routing after sign-in
 * is determined from the authenticated user returned by Main API (/api/v1/users/me).
 */
export default function HomePage() {
  redirect("/login");
}
