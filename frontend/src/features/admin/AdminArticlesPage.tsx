import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { usePagedList } from "@/features/garages/usePagedList";
import { Empty, Page, TextAreaField } from "@/features/repairs/ui";
import { N_ } from "@/i18n";
import { useToast } from "@/shared/ui/toastContext";

import { AdminNav } from "./AdminNav";
import { adminArticlesApi } from "./api";
import type { AdminArticle, ArticleStatus } from "./api";
import { describeAdminError } from "./errors";

const TABS: readonly { status: ArticleStatus; label: string }[] = [
  { status: "PUBLISHED", label: N_("Published") },
  { status: "DRAFT", label: N_("Drafts") },
  { status: "ARCHIVED", label: N_("Archived") },
];
const MAX_VARIANTS = 10;

/** /admin/help-articles: what the help assistant may answer from. Admins only (the API enforces it). */
export function AdminArticlesPage({ user }: { user: User }) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<ArticleStatus>("PUBLISHED");
  // A new key reloads the list after a change.
  const [version, setVersion] = useState(0);
  const [adding, setAdding] = useState(false);
  if (user.role !== "ADMIN") return <Navigate to="/" replace />;
  return (
    <Page
      title={t("Help articles")}
      intro={t("The help assistant answers only from published articles. Drafts and archived articles are never used.")}
      actions={<Button onClick={() => setAdding(true)}>{t("New article")}</Button>}
    >
      <AdminNav />
      <div role="tablist" aria-label={t("Article status")} className="flex flex-wrap gap-2">
        {TABS.map((tab) => (
          <Button
            key={tab.status}
            role="tab"
            aria-selected={status === tab.status}
            variant={status === tab.status ? "default" : "outline"}
            onClick={() => setStatus(tab.status)}
          >
            {t(tab.label)}
          </Button>
        ))}
      </div>
      <ArticleList key={`${status}:${version}`} status={status} onChanged={() => setVersion((v) => v + 1)} />
      {adding ? (
        <ArticleDialog
          onClose={() => setAdding(false)}
          onSaved={() => {
            setAdding(false);
            setStatus("DRAFT");
            setVersion((v) => v + 1);
          }}
        />
      ) : null}
    </Page>
  );
}

function ArticleList({ status, onChanged }: { status: ArticleStatus; onChanged: () => void }) {
  const { t } = useTranslation();
  const list = usePagedList<AdminArticle>(`admin-articles:${status}`, (offset, signal) =>
    adminArticlesApi.list(status, offset, { signal }),
  );
  if (list.status === "loading") return <p role="status">{t("Loading…")}</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeAdminError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>{t("No articles here.")}</Empty>;
  return (
    <>
      <p className="text-sm text-slate-600">{t("Articles: {{count}}", { count: list.total })}</p>
      <ul className="grid gap-3">
        {list.items.map((article) => (
          <ArticleItem key={article.id} article={article} onChanged={onChanged} />
        ))}
      </ul>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </>
  );
}

function ArticleItem({ article, onChanged }: { article: AdminArticle; onChanged: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      toast({ title: done });
      onChanged();
    } catch (err) {
      setError(describeAdminError(err));
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5">
      <article aria-label={article.question} className="grid gap-3">
        <h2 className="font-semibold">{article.question}</h2>
        <p className="whitespace-pre-line text-slate-700">{article.answer}</p>
        {article.variants.length > 0 ? (
          <p className="text-sm text-slate-600">
            {t("Also asked as:")} {article.variants.join(" · ")}
          </p>
        ) : null}
        <FormError message={error} />
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setEditing(true)}>
            {t("Edit")}
          </Button>
          {article.status !== "PUBLISHED" ? (
            <Button disabled={busy} onClick={() => void run(() => adminArticlesApi.publish(article.id), t("Article published"))}>
              {t("Publish")}
            </Button>
          ) : null}
          {article.status !== "ARCHIVED" ? (
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => void run(() => adminArticlesApi.archive(article.id), t("Article archived"))}
            >
              {t("Archive")}
            </Button>
          ) : null}
        </div>
      </article>
      {editing ? (
        <ArticleDialog
          article={article}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            onChanged();
          }}
        />
      ) : null}
    </li>
  );
}

function ArticleDialog({ article, onClose, onSaved }: { article?: AdminArticle; onClose: () => void; onSaved: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [question, setQuestion] = useState(article?.question ?? "");
  const [answer, setAnswer] = useState(article?.answer ?? "");
  const [variants, setVariants] = useState(article?.variants.join("\n") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    const body = {
      question: question.trim(),
      answer: answer.trim(),
      variants: variants.split("\n").map((line) => line.trim()).filter(Boolean),
    };
    if ([body.question, body.answer, ...body.variants].some((text) => text.length < 3)) {
      setError(t("Write a question and an answer. Each line needs at least 3 characters."));
      return;
    }
    if (body.variants.length > MAX_VARIANTS || body.variants.some((line) => line.length > 200)) {
      setError(t("Add at most 10 other wordings, each up to 200 characters."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await (article ? adminArticlesApi.update(article.id, body) : adminArticlesApi.create(body));
      toast({ title: t("Article saved") });
      onSaved();
    } catch (err) {
      setError(describeAdminError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>{article ? t("Edit article") : t("New article")}</DialogTitle>
        <DialogDescription>
          {article?.status === "PUBLISHED"
            ? t("This article is published: your changes reach visitors at once.")
            : t("It is saved as a draft until you publish it. Write only what is true on the site today.")}
        </DialogDescription>
        <form onSubmit={(e) => void save(e)} className="grid gap-4" noValidate>
          <FormField label={t("Question")} maxLength={200} value={question} onChange={(e) => setQuestion(e.target.value)} />
          <TextAreaField label={t("Approved answer")} rows={6} maxLength={4000} value={answer} onChange={(e) => setAnswer(e.target.value)} />
          <TextAreaField
            label={t("Other ways to ask it")}
            hint={t("One per line. They help the assistant find this article.")}
            rows={3}
            value={variants}
            onChange={(e) => setVariants(e.target.value)}
          />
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
