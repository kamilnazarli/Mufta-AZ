import { useState } from "react";
import type { FormEvent } from "react";
import { Flag, Heart, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useAuth } from "@/features/accounts/authContext";
import { FormError } from "@/features/accounts/FormField";
import { formatDate, localName } from "@/features/garages/format";
import { MessageButton } from "@/features/messages/MessageButton";
import { describeRepairError } from "@/features/repairs/errors";
import { Card, Loaded, Page, TextAreaField } from "@/features/repairs/ui";
import { cn } from "@/lib/utils";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toastContext";

import { communityApi } from "./api";
import type { Comment, PostDetail } from "./api";
import { carLabel } from "./carLabel";
import { AuthorLine } from "./parts";

/** /community/:postId: one post, its comments, likes and reports. */
export function PostPage() {
  const { postId = "" } = useParams();
  const post = useResource(`post:${postId}`, (signal) => communityApi.post(postId, { signal }));
  return <Loaded resource={post}>{(data) => <PostView post={data} onChange={post.set} />}</Loaded>;
}

type Target = { kind: "post"; id: string } | { kind: "comment"; id: string };

function PostView({ post, onChange }: { post: PostDetail; onChange: (p: PostDetail) => void }) {
  const { t } = useTranslation();
  const { state } = useAuth();
  const canWrite = state.status === "authenticated" && state.user.role !== "ADMIN";
  const [reporting, setReporting] = useState<Target | null>(null);
  const [deleting, setDeleting] = useState<Target | null>(null);
  const [removed, setRemoved] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  // The post comes with the first comments; later pages are added here.
  const [later, setLater] = useState<Comment[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const firstIds = new Set(post.comments.map((c) => c.id));
  const comments = [...post.comments, ...later.filter((c) => !firstIds.has(c.id))].filter((c) => !removed.has(c.id));
  const commentCount = post.comment_count - removed.size;

  async function loadMore() {
    setLoadingMore(true);
    setError(null);
    try {
      const page = await communityApi.comments(post.id, comments.length);
      setLater((current) => [...current, ...page.items.filter((c) => !current.some((k) => k.id === c.id))]);
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setLoadingMore(false);
    }
  }

  function onCommented(updated: PostDetail) {
    onChange(updated);
    // A new comment goes last; load it when it is beyond the first page.
    if (updated.comment_count > updated.comments.length) void loadMore();
  }

  async function toggleLike() {
    setError(null);
    try {
      const updated = await communityApi.like(post.id, !post.liked_by_me);
      onChange({ ...post, like_count: updated.like_count, liked_by_me: updated.liked_by_me });
    } catch (err) {
      setError(describeRepairError(err));
    }
  }

  return (
    <Page
      title={post.title}
      intro={
        <span className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-semibold text-sky-700">{post.category ? localName(post.category) : t("General")}</span>
          {carLabel(post) ? <span>· {carLabel(post)}</span> : null}
          <span>·</span>
          <AuthorLine name={post.author_name} role={post.author_role} date={formatDate(post.created_at)} />
        </span>
      }
      back={{ to: "/community", label: t("Community") }}
    >
      <Card title={t("Question")}>
        <p className="whitespace-pre-line">{post.body}</p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            aria-pressed={post.liked_by_me}
            disabled={!canWrite}
            onClick={() => void toggleLike()}
            title={canWrite ? undefined : t("Log in to like posts")}
          >
            <Heart aria-hidden="true" className={cn(post.liked_by_me && "fill-rose-500 text-rose-500")} />
            {post.liked_by_me ? t("Liked") : t("Like")} · {post.like_count}
          </Button>
          {state.status === "authenticated" && !post.is_mine ? (
            <MessageButton target={{ via_post_id: post.id }} label={t("Message {{name}}", { name: post.author_name })} />
          ) : null}
          {canWrite && !post.is_mine ? (
            <Button variant="ghost" onClick={() => setReporting({ kind: "post", id: post.id })}>
              <Flag aria-hidden="true" /> {t("Report")}
            </Button>
          ) : null}
          {post.is_mine ? (
            <Button variant="ghost" onClick={() => setDeleting({ kind: "post", id: post.id })}>
              <Trash2 aria-hidden="true" /> {t("Delete post")}
            </Button>
          ) : null}
        </div>
        <FormError message={error} />
        <p className="mt-4 text-xs text-slate-500">{t("Advice here is not a diagnosis. Have a garage check your car before you drive it.")}</p>
      </Card>

      <Card title={t("Comments ({{count}})", { count: commentCount })}>
        {comments.length === 0 ? <p className="text-slate-600">{t("No comments yet.")}</p> : null}
        <ul className="grid gap-4">
          {comments.map((c) => (
            <li key={c.id} className="border-b border-slate-100 pb-4 last:border-0 last:pb-0">
              <article aria-label={t("Comment by {{name}}", { name: c.author_name })}>
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-500">
                  <AuthorLine name={c.author_name} role={c.author_role} date={formatDate(c.created_at)} />
                  {!c.is_mine && state.status === "authenticated" ? (
                    <span className="flex gap-1">
                      <MessageButton target={{ via_comment_id: c.id }} size="sm" variant="ghost" label={t("Message")} />
                      {canWrite ? (
                        <Button variant="ghost" size="sm" onClick={() => setReporting({ kind: "comment", id: c.id })}>
                          <Flag aria-hidden="true" /> {t("Report")}
                        </Button>
                      ) : null}
                    </span>
                  ) : null}
                  {c.is_mine ? (
                    <Button variant="ghost" size="sm" onClick={() => setDeleting({ kind: "comment", id: c.id })}>
                      <Trash2 aria-hidden="true" /> {t("Delete")}
                    </Button>
                  ) : null}
                </div>
                <p className="mt-1 whitespace-pre-line">{c.body}</p>
              </article>
            </li>
          ))}
        </ul>
        {comments.length < commentCount ? (
          <Button variant="outline" className="mt-4" onClick={() => void loadMore()} disabled={loadingMore}>
            {loadingMore ? t("Loading…") : t("Show more comments ({{count}})", { count: commentCount - comments.length })}
          </Button>
        ) : null}
        {canWrite ? (
          <CommentForm postId={post.id} onPosted={onCommented} />
        ) : state.status === "anonymous" ? (
          <p className="mt-4 text-sm">
            <Link to="/login" className="text-sky-700 underline">
              {t("Log in to comment")}
            </Link>
          </p>
        ) : null}
      </Card>

      {reporting ? <ReportDialog target={reporting} onClose={() => setReporting(null)} /> : null}
      {deleting ? (
        <DeleteDialog
          target={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={(target) => {
            setDeleting(null);
            if (target.kind === "comment") setRemoved((current) => new Set(current).add(target.id));
          }}
        />
      ) : null}
    </Page>
  );
}

function CommentForm({ postId, onPosted }: { postId: string; onPosted: (p: PostDetail) => void }) {
  const { t } = useTranslation();
  const [body, setBody] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!body.trim() || pending) return;
    setPending(true);
    setError(null);
    try {
      onPosted(await communityApi.comment(postId, body.trim()));
      setBody("");
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="mt-6 grid gap-3">
      <TextAreaField label={t("Your comment")} rows={3} maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} />
      <FormError message={error} />
      <div>
        <Button type="submit" disabled={pending || !body.trim()}>
          {pending ? t("Sending…") : t("Comment")}
        </Button>
      </div>
    </form>
  );
}

function ReportDialog({ target, onClose }: { target: Target; onClose: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setPending(true);
    setError(null);
    try {
      const text = reason.trim();
      await (target.kind === "post" ? communityApi.reportPost(target.id, text) : communityApi.reportComment(target.id, text));
      toast({ title: t("Thank you. An admin will review it.") });
      onClose();
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>{target.kind === "post" ? t("Report this post?") : t("Report this comment?")}</DialogTitle>
        <DialogDescription>{t("An admin reviews every report. It stays visible until they decide.")}</DialogDescription>
        <TextAreaField label={t("What is wrong with it?")} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button variant="destructive" disabled={pending || reason.trim().length < 3} onClick={() => void send()}>
            {pending ? t("Sending…") : t("Send report")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function DeleteDialog({ target, onClose, onDeleted }: { target: Target; onClose: () => void; onDeleted: (t: Target) => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setPending(true);
    setError(null);
    try {
      if (target.kind === "post") {
        await communityApi.deletePost(target.id);
        toast({ title: t("Post deleted") });
        void navigate("/community");
      } else {
        await communityApi.deleteComment(target.id);
        toast({ title: t("Comment deleted") });
      }
      onDeleted(target);
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>{target.kind === "post" ? t("Delete this post?") : t("Delete this comment?")}</DialogTitle>
        <DialogDescription>
          {target.kind === "post"
            ? t("The post and its comments disappear for everyone. You cannot undo this.")
            : t("The comment disappears for everyone. You cannot undo this.")}
        </DialogDescription>
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button variant="destructive" disabled={pending} onClick={() => void remove()}>
            {pending ? t("Deleting…") : t("Delete")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
