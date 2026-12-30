"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, FileKey2, Lock, ScrollText, ShieldCheck, ShieldOff } from "lucide-react";
import { MockModeBanner } from "@/components/layout/MockModeBanner";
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
    <div className="flex min-h-screen flex-col">
      <div data-theme="light">
        <MockModeBanner />
      </div>

      <div className="grid flex-1 lg:grid-cols-12">
        {/* Left brand panel — dark enterprise security framing */}
        <section
          data-theme="dark"
          className="relative hidden flex-col justify-between overflow-hidden bg-[var(--bg)] p-10 text-[var(--text-primary)] lg:col-span-6 lg:flex xl:p-14"
        >
          <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-[var(--accent)]/10 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 -left-24 h-80 w-80 rounded-full bg-[var(--info)]/10 blur-3xl" />

          <div className="relative flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent)] text-[var(--accent-text)] shadow-md">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-lg font-semibold tracking-tight">VaultIQ</p>
              <p className="text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
                Secure Document Management
              </p>
            </div>
          </div>

          <div className="relative max-w-lg space-y-6">
            <h1 className="text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
              Cryptographic protection enforced by explicit policy and risk-aware controls.
            </h1>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              VaultIQ combines authenticated document encryption with owner-defined access policies, privacy-minimized behavioural risk intelligence, and traceable audit records.
            </p>

            <div className="grid gap-3 pt-2 sm:grid-cols-2">
              {[
                { icon: <Lock className="h-4 w-4" />, title: "AES-256-GCM", desc: "Unique DEK per document; fail-closed decryption." },
                { icon: <ShieldOff className="h-4 w-4" />, title: "Explicit Deny Wins", desc: "Default deny enforced strictly in the Main Backend." },
                { icon: <FileKey2 className="h-4 w-4" />, title: "Privacy-Minimized ML", desc: "Risk service never sees files or keys." },
                { icon: <ScrollText className="h-4 w-4" />, title: "Traceable Audits", desc: "Append-oriented logs linked by correlation ID." },
              ].map((item) => (
                <div
                  key={item.title}
                  className="rounded-xl border border-[var(--border)] bg-[var(--surface)]/80 p-3.5"
                >
                  <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-[var(--accent)]">
                    {item.icon}
                    <span>{item.title}</span>
                  </div>
                  <p className="text-[11px] leading-relaxed text-[var(--text-muted)]">{item.desc}</p>
                </div>
              ))}
            </div>
          </div>

          <p className="relative text-xs text-[var(--text-muted)]">
            Hybrid workspace: Light enterprise view for employees · Dark security console for administrators
          </p>
        </section>

        {/* Right login form — clean light surface */}
        <section
          data-theme="light"
          className="flex items-center justify-center bg-[var(--bg)] px-6 py-12 text-[var(--text-primary)] lg:col-span-6"
        >
          <div className="w-full max-w-md rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-8 shadow-[var(--shadow-md)]">
            <div className="mb-6 flex items-center gap-2.5 lg:hidden">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--accent)] text-[var(--accent-text)]">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <span className="text-base font-semibold">VaultIQ</span>
            </div>

            <div className="mb-6">
              <h2 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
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
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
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

              <Button type="submit" size="lg" loading={submitting} className="w-full">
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
