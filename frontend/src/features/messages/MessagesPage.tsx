import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { FormError } from "@/features/accounts/FormField";
import { usePagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { formatDateTime } from "@/features/repairs/format";
import { Card, Empty, Loaded, Page, TextAreaField } from "@/features/repairs/ui";
import { cn } from "@/lib/utils";
import { useResource } from "@/shared/api/useResource";

import { messagesApi } from "./api";
import type { ChatMessage, Conversation, ConversationDetail } from "./api";

const REFRESH_MS = 15_000;

function title(c: Conversation): string {
  return c.as_garage ? `${c.counterpart.name} → ${c.as_garage}` : c.counterpart.name;
}

/** /messages: your conversations, and your garage's. */
export function MessagesPage() {
  const { t } = useTranslation();
  const list = usePagedList<Conversation>("conversations", (offset, signal) => messagesApi.list(offset, { signal }));
  return (
    <Page title={t("Messages")} intro={t("Talk to garages and other drivers here. Phone numbers and emails are never shown.")}>
      {list.status === "loading" ? <p role="status">{t("Loading…")}</p> : null}
      {list.status === "error" ? <p role="alert" className="text-red-800">{describeRepairError(list.error)}</p> : null}
      {list.status === "ready" && list.items.length === 0 ? (
        <Empty>{t("No messages yet. Open a garage's page or a community post to start a conversation.")}</Empty>
      ) : null}
      {list.status === "ready" && list.items.length > 0 ? (
        <ul className="grid gap-2">
          {list.items.map((c) => (
            <li key={c.id}>
              <Link
                to={`/messages/${c.id}`}
                className={cn(
                  "flex items-start justify-between gap-4 rounded-xl border p-4 hover:border-sky-300",
                  c.unread ? "border-sky-200 bg-sky-50" : "border-slate-200 bg-white",
                )}
              >
                <span className="min-w-0">
                  <span className={cn("block truncate", c.unread && "font-semibold")}>
                    {c.unread ? <span className="sr-only">{t("Unread:")} </span> : null}
                    {title(c)}
                  </span>
                  <span className="block truncate text-sm text-slate-600">{c.blocked ? t("Blocked") : (c.last_message ?? t("No messages yet"))}</span>
                </span>
                {c.last_message_at ? <span className="shrink-0 text-xs text-slate-500">{formatDateTime(c.last_message_at)}</span> : null}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {list.status === "ready" && list.items.length < list.total ? (
        <Button variant="outline" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
          {t("Show more")}
        </Button>
      ) : null}
    </Page>
  );
}

/** /messages/:conversationId: one conversation. Refreshes every 15 seconds while open. */
export function ConversationPage() {
  const { conversationId = "" } = useParams();
  const conversation = useResource(`conversation:${conversationId}`, (signal) => messagesApi.open(conversationId, { signal }));
  const { reload } = conversation;
  useEffect(() => {
    const timer = window.setInterval(reload, REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [reload]);
  return <Loaded resource={conversation}>{(data) => <Thread conversation={data} onChange={conversation.set} />}</Loaded>;
}

function Thread({ conversation, onChange }: { conversation: ConversationDetail; onChange: (c: ConversationDetail) => void }) {
  const { t } = useTranslation();
  const [body, setBody] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  // Older pages loaded on request. The 15-second refresh only replaces the latest page.
  // shortcut: if more than a page of new messages arrives after older pages were loaded,
  // the messages between them are skipped until the page is reopened; rate limits make it unlikely.
  const [older, setOlder] = useState<{ messages: ChatMessage[]; hasEarlier: boolean } | null>(null);
  const [loadingEarlier, setLoadingEarlier] = useState(false);
  const latestIds = new Set(conversation.messages.map((m) => m.id));
  const messages = [...(older?.messages.filter((m) => !latestIds.has(m.id)) ?? []), ...conversation.messages];
  const hasEarlier = older ? older.hasEarlier : conversation.has_earlier;
  const lastId = conversation.messages.at(-1)?.id;

  // Braces matter: newer browsers return a Promise from scrollIntoView, and React
  // would treat a returned value as a cleanup function and crash calling it.
  // Keyed on the newest message, so loading older ones does not jump to the bottom.
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [lastId]);

  async function loadEarlier() {
    const first = messages[0];
    if (!first) return;
    setLoadingEarlier(true);
    setError(null);
    try {
      const page = await messagesApi.earlier(conversation.id, first.id);
      setOlder((current) => ({ messages: [...page.messages, ...(current?.messages ?? [])], hasEarlier: page.has_earlier }));
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setLoadingEarlier(false);
    }
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    if (!body.trim() || pending) return;
    setPending(true);
    setError(null);
    try {
      onChange(await messagesApi.send(conversation.id, body.trim()));
      setBody("");
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setPending(false);
    }
  }

  async function toggleBlock() {
    setError(null);
    try {
      const updated = await messagesApi.block(conversation.id, !conversation.blocked);
      onChange({ ...conversation, ...updated });
    } catch (err) {
      setError(describeRepairError(err));
    }
  }

  const { counterpart } = conversation;
  return (
    <Page
      title={title(conversation)}
      intro={
        counterpart.garage_slug ? (
          <Link to={`/garages/${counterpart.garage_slug}`} className="text-sky-700 underline-offset-4 hover:underline">
            {t("View the garage's page")}
          </Link>
        ) : conversation.as_garage ? (
          t("You answer for {{garage}}; the other staff see this conversation too.", { garage: conversation.as_garage })
        ) : null
      }
      back={{ to: "/messages", label: t("Messages") }}
      actions={
        !conversation.blocked || conversation.blocked_by_me ? (
          <Button variant="outline" onClick={() => void toggleBlock()}>
            {conversation.blocked ? t("Unblock") : t("Block")}
          </Button>
        ) : null
      }
    >
      <Card title={t("Conversation")}>
        {messages.length === 0 ? <p className="text-slate-600">{t("No messages yet. Say hello.")}</p> : null}
        {hasEarlier ? (
          <Button variant="outline" className="mb-4" onClick={() => void loadEarlier()} disabled={loadingEarlier}>
            {loadingEarlier ? t("Loading…") : t("Show earlier messages")}
          </Button>
        ) : null}
        <ol className="grid gap-3" aria-label={t("Messages")}>
          {messages.map((m) => (
            <li key={m.id} className={cn("flex", m.sent_by_me ? "justify-end" : "justify-start")}>
              <div className={cn("max-w-[80%] rounded-2xl px-4 py-2", m.sent_by_me ? "bg-sky-600 text-white" : "bg-slate-100 text-slate-900")}>
                <p className="sr-only">{m.sent_by_me ? t("You") : m.sender_name}:</p>
                <p className="whitespace-pre-line">{m.body}</p>
                <p className={cn("mt-1 text-xs", m.sent_by_me ? "text-sky-100" : "text-slate-500")}>{formatDateTime(m.created_at)}</p>
              </div>
            </li>
          ))}
        </ol>
        <div ref={end} />
        {conversation.blocked ? (
          <p role="status" className="mt-4 rounded-lg bg-slate-100 p-3 text-sm text-slate-700">
            {conversation.blocked_by_me ? t("You blocked this conversation. Unblock it to write again.") : t("This conversation is blocked.")}
          </p>
        ) : (
          <form onSubmit={(e) => void send(e)} className="mt-6 grid gap-3">
            <TextAreaField label={t("Your message")} rows={3} maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} />
            <div>
              <Button type="submit" disabled={pending || !body.trim()}>
                {pending ? t("Sending…") : t("Send")}
              </Button>
            </div>
          </form>
        )}
        <FormError message={error} />
      </Card>
    </Page>
  );
}
