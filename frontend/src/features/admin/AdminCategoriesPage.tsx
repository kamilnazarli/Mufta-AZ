import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { Card, Empty, Loaded, Page } from "@/features/repairs/ui";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toastContext";

import { AdminNav } from "./AdminNav";
import { adminCategoriesApi } from "./api";
import type { AdminCategory } from "./api";
import { describeAdminError } from "./errors";
import { Badge } from "./parts";

const CODE_PATTERN = /^[A-Z][A-Z_]*$/;

/** /admin/categories: the repair types customers and garages choose from. Admins only (the API enforces it). */
export function AdminCategoriesPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const categories = useResource("admin-categories", (signal) => adminCategoriesApi.list({ signal }));
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page
      title={t("Service categories")}
      intro={t("The repair types customers choose for a request and garages offer. Hidden categories stay on existing requests, bookings and posts.")}
    >
      <AdminNav />
      <NewCategoryCard onCreated={categories.reload} />
      <Loaded resource={categories}>
        {(list) =>
          list.length === 0 ? (
            <Empty>{t("No categories yet.")}</Empty>
          ) : (
            <ul className="grid gap-3">
              {list.map((c) => (
                <CategoryItem key={c.id} category={c} onChanged={categories.reload} />
              ))}
            </ul>
          )
        }
      </Loaded>
    </Page>
  );
}

function NewCategoryCard({ onCreated }: { onCreated: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [code, setCode] = useState("");
  const [nameEn, setNameEn] = useState("");
  const [nameAz, setNameAz] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const normalized = code.trim().toUpperCase();
  const codeError = normalized !== "" && !CODE_PATTERN.test(normalized) ? t("Use capital letters and _ only, starting with a letter.") : null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (codeError) {
      setError(t("Fix the code first."));
      return;
    }
    if (!normalized || !nameEn.trim() || !nameAz.trim()) {
      setError(t("Fill in the code and both names."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await adminCategoriesApi.create({ code: normalized, name_en: nameEn.trim(), name_az: nameAz.trim() });
      toast({ title: t("{{name}} added", { name: created.name_en }), description: t("It is shown at once, at the end of the list.") });
      setCode("");
      setNameEn("");
      setNameAz("");
      onCreated();
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={t("Add a category")}>
      <form onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
        <div className="grid gap-4 sm:grid-cols-3">
          <FormField
            label={t("Code")}
            hint={t("For example GLASS. It cannot be changed later.")}
            maxLength={40}
            autoCapitalize="characters"
            value={code}
            error={codeError}
            onChange={(e) => setCode(e.target.value)}
          />
          <FormField label={t("English name")} maxLength={80} value={nameEn} onChange={(e) => setNameEn(e.target.value)} />
          <FormField label={t("Azerbaijani name")} maxLength={80} value={nameAz} onChange={(e) => setNameAz(e.target.value)} />
        </div>
        <FormError message={error} />
        <div>
          <Button type="submit" disabled={busy}>
            {busy ? t("Adding…") : t("Add category")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function CategoryItem({ category, onChanged }: { category: AdminCategory; onChanged: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const blocked = category.is_active && category.open_request_count > 0;

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      if (category.is_active) {
        await adminCategoriesApi.hide(category.id);
        toast({ title: t("{{name}} hidden", { name: category.name_en }) });
      } else {
        await adminCategoriesApi.show(category.id);
        toast({ title: t("{{name}} shown again", { name: category.name_en }) });
      }
      onChanged();
    } catch (err) {
      setError(describeAdminError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={category.name_en} className="grid gap-2">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-semibold">
              {category.name_en} <span className="font-normal text-slate-600">· {category.name_az}</span>
            </p>
            <p className="text-sm text-slate-600">
              <code>{category.code}</code> · {t("position {{position}}", { position: category.position })}
            </p>
            <p className="text-sm text-slate-600">
              {t("Offered by {{count}} garages", { count: category.garage_count })} ·{" "}
              {t("{{count}} open requests", { count: category.open_request_count })}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {category.is_active ? null : <Badge label={t("Hidden")} tone="bg-slate-200 text-slate-700" />}
            <Button variant="outline" onClick={() => setEditing(true)}>
              {t("Edit")}
            </Button>
            <Button variant="outline" disabled={busy || blocked} onClick={() => void toggle()}>
              {category.is_active ? (busy ? t("Hiding…") : t("Hide")) : busy ? t("Showing…") : t("Show")}
            </Button>
          </div>
        </div>
        {blocked ? (
          <p className="text-xs text-slate-500">{t("It can be hidden once its open requests are booked, cancelled or closed.")}</p>
        ) : null}
        <FormError message={error} />
      </article>
      {editing ? (
        <EditDialog
          category={category}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            toast({ title: t("Category saved") });
            onChanged();
          }}
        />
      ) : null}
    </li>
  );
}

function EditDialog({ category, onClose, onSaved }: { category: AdminCategory; onClose: () => void; onSaved: () => void }) {
  const { t } = useTranslation();
  const [nameEn, setNameEn] = useState(category.name_en);
  const [nameAz, setNameAz] = useState(category.name_az);
  const [position, setPosition] = useState(String(category.position));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    const pos = Number(position);
    if (!nameEn.trim() || !nameAz.trim()) {
      setError(t("Both names are needed."));
      return;
    }
    if (!Number.isInteger(pos) || pos < 0 || pos > 1000) {
      setError(t("The position must be a whole number from 0 to 1000."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await adminCategoriesApi.update(category.id, { name_en: nameEn.trim(), name_az: nameAz.trim(), position: pos });
      onSaved();
    } catch (err) {
      setError(describeAdminError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>{t("Edit {{name}}", { name: category.name_en })}</DialogTitle>
        <DialogDescription>
          {t("The code {{code}} stays the same. Lists are ordered by position, smallest first.", { code: category.code })}
        </DialogDescription>
        <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
          <FormField label={t("English name")} maxLength={80} value={nameEn} onChange={(e) => setNameEn(e.target.value)} />
          <FormField label={t("Azerbaijani name")} maxLength={80} value={nameAz} onChange={(e) => setNameAz(e.target.value)} />
          <FormField label={t("Position")} inputMode="numeric" value={position} onChange={(e) => setPosition(e.target.value)} />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("Cancel")}
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? t("Saving…") : t("Save")}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
