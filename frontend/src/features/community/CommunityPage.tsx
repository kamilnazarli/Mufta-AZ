import { useState } from "react";
import type { FormEvent } from "react";
import { Heart, MessageSquare } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useAuth } from "@/features/accounts/AuthProvider";
import { FormError, FormField } from "@/features/accounts/FormField";
import { garagesApi } from "@/features/garages/api";
import { formatDate } from "@/features/garages/format";
import { usePagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { Empty, Page, SelectField, TextAreaField } from "@/features/repairs/ui";
import { useResource } from "@/shared/api/useResource";

import { communityApi } from "./api";
import type { Post, PostInput } from "./api";
import { AuthorLine, carLabel } from "./parts";

/** /community: car questions and advice from drivers and garages. Reading is public. */
export function CommunityPage() {
  const { state } = useAuth();
  const navigate = useNavigate();
  const categories = useResource("categories", (signal) => garagesApi.categories({ signal }));
  const [categoryId, setCategoryId] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [writing, setWriting] = useState(false);
  const canWrite = state.status === "authenticated" && state.user.role !== "ADMIN";

  return (
    <Page
      title="Community"
      intro="Ask car questions and get advice from other drivers and from garages. Advice here is not a diagnosis: have a garage check your car."
      actions={
        canWrite ? (
          <Button onClick={() => setWriting(true)}>Ask a question</Button>
        ) : state.status === "anonymous" ? (
          <Button asChild variant="outline">
            <Link to="/login">Log in to post</Link>
          </Button>
        ) : null
      }
    >
      <form
        role="search"
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setQ(search);
        }}
      >
        <SelectField label="Topic" className="w-52" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">All topics</option>
          {categories.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name_en}
            </option>
          ))}
        </SelectField>
        <div className="min-w-56 flex-1">
          <FormField label="Search" value={search} maxLength={100} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <Button type="submit" variant="outline">
          Search
        </Button>
      </form>

      <PostList filter={{ categoryId, q }} />

      {writing && categories.data ? (
        <NewPostDialog
          categories={categories.data}
          onClose={() => setWriting(false)}
          onPosted={(id) => void navigate(`/community/${id}`)}
        />
      ) : null}
    </Page>
  );
}

function PostList({ filter }: { filter: { categoryId: string; q: string } }) {
  const list = usePagedList<Post>(`posts:${filter.categoryId}:${filter.q}`, (offset, signal) =>
    communityApi.posts(offset, filter, { signal }),
  );
  if (list.status === "loading") return <p role="status">Loading…</p>;
  if (list.status === "error") return <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p>;
  if (list.items.length === 0) return <Empty>No posts here yet. Be the first to ask.</Empty>;
  return (
    <>
      <ul className="grid gap-3">
        {list.items.map((post) => (
          <li key={post.id}>
            <Link to={`/community/${post.id}`} className="block rounded-2xl border border-slate-200 bg-white p-5 hover:border-sky-300">
              <p className="text-xs font-semibold uppercase tracking-wide text-sky-700">
                {post.category?.name_en ?? "General"}
                {carLabel(post) ? ` · ${carLabel(post)}` : ""}
              </p>
              <h2 className="mt-1 text-lg font-semibold">{post.title}</h2>
              <p className="mt-1 text-slate-600">{post.excerpt}</p>
              <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-slate-500">
                <AuthorLine name={post.author_name} role={post.author_role} date={formatDate(post.created_at)} />
                <span className="inline-flex items-center gap-1">
                  <Heart aria-hidden="true" className="size-4" /> {post.like_count}
                  <span className="sr-only">likes</span>
                </span>
                <span className="inline-flex items-center gap-1">
                  <MessageSquare aria-hidden="true" className="size-4" /> {post.comment_count}
                  <span className="sr-only">comments</span>
                </span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          Show more
        </Button>
      ) : null}
    </>
  );
}

type Draft = { category_id: string; title: string; body: string; car_make: string; car_model: string; car_year: string };

function problems(d: Draft): Partial<Record<keyof Draft, string>> {
  const out: Partial<Record<keyof Draft, string>> = {};
  if (!d.category_id) out.category_id = "Choose a topic.";
  if (d.title.trim().length < 5) out.title = "Use at least 5 characters.";
  if (d.body.trim().length < 10) out.body = "Write at least 10 characters.";
  const year = Number(d.car_year);
  if (d.car_year && (year < 1950 || year > new Date().getFullYear() + 1)) out.car_year = "Enter a real year.";
  return out;
}

export function toPostInput(d: Draft): PostInput {
  return {
    category_id: d.category_id,
    title: d.title.trim(),
    body: d.body.trim(),
    car_make: d.car_make.trim() || null,
    car_model: d.car_model.trim() || null,
    car_year: d.car_year ? Number(d.car_year) : null,
  };
}

function NewPostDialog({
  categories,
  onClose,
  onPosted,
}: {
  categories: { id: string; name_en: string }[];
  onClose: () => void;
  onPosted: (id: string) => void;
}) {
  const [draft, setDraft] = useState<Draft>({ category_id: "", title: "", body: "", car_make: "", car_model: "", car_year: "" });
  const [touched, setTouched] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const issues = problems(draft);
  const shown = touched ? issues : {};
  const set = (change: Partial<Draft>) => setDraft((d) => ({ ...d, ...change }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (Object.keys(issues).length > 0 || pending) return;
    setPending(true);
    setError(null);
    try {
      const post = await communityApi.create(toPostInput(draft));
      onPosted(post.id);
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent className="max-w-xl">
        <DialogTitle>Ask the community</DialogTitle>
        <DialogDescription>Everyone can read your post. Your name is shown as first name and initial; your phone and email never are.</DialogDescription>
        <form onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
          <SelectField label="Topic" value={draft.category_id} error={shown.category_id} onChange={(e) => set({ category_id: e.target.value })}>
            <option value="">Choose a topic</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name_en}
              </option>
            ))}
          </SelectField>
          <FormField label="Title" value={draft.title} maxLength={150} error={shown.title} onChange={(e) => set({ title: e.target.value })} />
          <TextAreaField label="Your question or advice" rows={6} value={draft.body} maxLength={5000} error={shown.body} onChange={(e) => set({ body: e.target.value })} />
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField label="Car make (optional)" value={draft.car_make} maxLength={60} onChange={(e) => set({ car_make: e.target.value })} />
            <FormField label="Model (optional)" value={draft.car_model} maxLength={60} onChange={(e) => set({ car_model: e.target.value })} />
            <FormField
              label="Year (optional)"
              inputMode="numeric"
              value={draft.car_year}
              error={shown.car_year}
              onChange={(e) => set({ car_year: e.target.value.replace(/\D/g, "").slice(0, 4) })}
            />
          </div>
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? "Posting…" : "Post"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
