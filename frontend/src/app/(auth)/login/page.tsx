"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { MockModeBanner } from "@/components/layout/MockModeBanner";
import { HolographicShield } from "@/components/login/HolographicShield";
import { Button, FieldLabel, Input } from "@/components/ui/primitives";
import { useAuth } from "@/hooks/useAuth";
import { APP_CONFIG } from "@/lib/config";
import { validateEmail } from "@/lib/validators";
import { VaultIQApiError } from "@/types";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitCredentials(targetEmail: string, targetPassword: string) {
    setError(null);
    const emailErr = validateEmail(targetEmail);
    if (emailErr) {
      setError(emailErr);
      return;
    }
    if (!targetPassword) {
      setError("Password is required.");
      return;
    }

    setSubmitting(true);
    try {
      const user = await login({ email: targetEmail.trim(), password: targetPassword });
      router.replace(user.role === "admin" ? "/admin" : "/workspace");
    } catch (err) {
      if (err instanceof VaultIQApiError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Please verify your connection and try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitCredentials(email, password);
  }

  return (
    <div data-theme="dark" className="login-experience flex min-h-screen flex-col">
      <div>
        <MockModeBanner />
      </div>

      <div className="grid flex-1 lg:grid-cols-12">
        <section className="login-brand-panel relative hidden flex-col justify-between overflow-hidden lg:col-span-6 lg:flex">
          <div className="relative z-10 flex items-center gap-3">
            <div className="login-logo"><ShieldCheck className="h-6 w-6" /></div>
            <div>
              <p className="text-xl font-semibold tracking-tight">VaultIQ</p>
              <p className="text-[11px] font-medium uppercase tracking-[0.2em] text-[var(--text-muted)]">Document workspace</p>
            </div>
          </div>

          <div className="relative z-10 max-w-xl">
            <HolographicShield />
            <p className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--accent)]">VaultIQ workspace</p>
            <h1 className="text-4xl font-semibold leading-tight tracking-[-0.045em] xl:text-5xl">
              Your document workspace, in focus.
            </h1>
            <p className="mt-4 max-w-md text-base leading-relaxed text-[var(--text-secondary)]">
              Manage documents and review workspace activity in one considered interface.
            </p>
          </div>
          <p className="relative text-xs tracking-wide text-[var(--text-muted)]">VaultIQ · Document management</p>
        </section>

        {/* Login form */}
        <section
          className="login-form-panel flex items-center justify-center px-5 py-10 text-[var(--text-primary)] sm:px-8 lg:col-span-6"
        >
          <div className="login-glass-card w-full max-w-md p-6 sm:p-9">
            <div className="mb-6 flex items-center gap-2.5 lg:hidden">
              <HolographicShield compact />
              <span className="text-base font-semibold">VaultIQ</span>
            </div>

            <div className="mb-6">
              <h2 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                Sign in to VaultIQ
              </h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Sessions are secured via HttpOnly cookies enforced by the Main Backend.
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <FieldLabel htmlFor="login-email">Work email</FieldLabel>
                <Input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  placeholder="name@company.example"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={submitting}
                  className="login-field"
                />
              </div>

              <div>
                <FieldLabel htmlFor="login-password">Password</FieldLabel>
                <div className="relative">
                  <Input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    disabled={submitting}
                    className="login-field pr-11"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="login-visibility absolute right-2 top-1/2 -translate-y-1/2"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              {error && (
                <div
                  role="alert"
                  className="rounded-lg border border-[var(--danger-border)] bg-[var(--danger-soft)] px-3 py-2 text-xs text-[var(--danger)]"
                >
                  {error}
                </div>
              )}

              <Button type="submit" size="lg" loading={submitting} className="login-submit w-full">
                Sign in
              </Button>
            </form>

            {APP_CONFIG.isMockMode && (
              <div className="mt-6 border-t border-[var(--border)] pt-5">
                <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Phase 1 Mock Review Personas
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={submitting}
                    onClick={() => {
                      setEmail("ada.chen@vaultiq.demo");
                      setPassword("demo-password");
                      void submitCredentials("ada.chen@vaultiq.demo", "demo-password");
                    }}
                  >
                    Employee (Light UI)
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={submitting}
                    onClick={() => {
                      setEmail("priya.nair@vaultiq.demo");
                      setPassword("demo-password");
                      void submitCredentials("priya.nair@vaultiq.demo", "demo-password");
                    }}
                  >
                    Admin (Dark UI)
                  </Button>
                </div>
                <p className="mt-2 text-[11px] text-[var(--text-muted)]">
                  Mock shortcuts only appear when <span className="font-mono">NEXT_PUBLIC_DATA_MODE=mock</span>.
                </p>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
