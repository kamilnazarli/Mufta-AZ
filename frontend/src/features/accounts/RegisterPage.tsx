import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";

import { Button } from "@/components/ui/button";

import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "./api";
import { AccountLayout } from "./AccountLayout";
import { useAuth } from "./AuthProvider";
import { describeError } from "./errorMessages";
import type { ErrorField } from "./errorMessages";
import { FormError, FormField } from "./FormField";

type Errors = Partial<Record<ErrorField, string>>;

/** Quick checks for instant feedback; the server re-checks everything. */
function checkLocally(fullName: string, email: string, password: string): Errors {
  const errors: Errors = {};
  if (!fullName.trim()) errors.full_name = "Enter your name.";
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) errors.email = "Enter a valid email address.";
  if (password.length < PASSWORD_MIN_LENGTH) errors.password = `Use at least ${PASSWORD_MIN_LENGTH} characters.`;
  else if (password.length > PASSWORD_MAX_LENGTH) errors.password = `Use at most ${PASSWORD_MAX_LENGTH} characters.`;
  return errors;
}

export function RegisterPage() {
  const { state, register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [pending, setPending] = useState(false);

  if (state.status === "authenticated" && !pending) return <Navigate to="/account" replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const local = checkLocally(fullName, email, password);
    setErrors(local);
    if (Object.keys(local).length > 0) return;

    setPending(true);
    try {
      // Registration logs the new customer in straight away (owner decision).
      await register({ full_name: fullName.trim(), email: email.trim(), password });
      void navigate("/account", { replace: true });
    } catch (err) {
      const { field, text } = describeError(err);
      setErrors({ [field]: text });
      setPending(false);
    }
  }

  return (
    <AccountLayout
      title="Create your account"
      intro={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-sky-700 underline-offset-4 hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} noValidate className="grid gap-4">
        <FormError message={errors.form ?? null} />
        <FormField
          label="Full name"
          autoComplete="name"
          required
          maxLength={120}
          value={fullName}
          error={errors.full_name}
          onChange={(e) => setFullName(e.target.value)}
        />
        <FormField
          label="Email"
          type="email"
          autoComplete="email"
          required
          maxLength={254}
          value={email}
          error={errors.email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <FormField
          label="Password"
          type="password"
          autoComplete="new-password"
          required
          hint={`At least ${PASSWORD_MIN_LENGTH} characters. A short phrase is easiest to remember.`}
          value={password}
          error={errors.password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" size="lg" className="mt-2 h-10" disabled={pending}>
          {pending ? "Creating account…" : "Create account"}
        </Button>
        <p className="text-xs text-slate-500">
          Accounts here are for car owners. Garage accounts are set up with the Mufta.az team.
        </p>
      </form>
    </AccountLayout>
  );
}
