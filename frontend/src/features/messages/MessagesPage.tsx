import { useEffect } from "react";
import { MessageCircle } from "lucide-react";
import { Link, useParams } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { usePagedList } from "@/features/garages/usePagedList";
import type { PagedList } from "@/features/garages/usePagedList";
import { describeRepairError } from "@/features/repairs/errors";
import { cn } from "@/lib/utils";

import { messagesApi } from "./api";
import type { Conversation } from "./api";
import { conversationTitle, formatListTime } from "./chatFormat";
import { ChatThread } from "./ChatThread";
import { Avatar } from "./parts";
import { useVisibleInterval } from "./useVisibleInterval";

const LIST_REFRESH_MS = 15_000;

// The page remounts on every route change, so the last list is kept here to show at once
// while the fresh one loads (no "Loading…" flash when switching chats).
let lastList: { items: Conversation[]; total: number } | null = null;

/** /messages: the chat list (and, on wide screens, a prompt to pick a chat). */
export function MessagesPage() {
  return <MessagesScreen activeId={null} />;
}

/** /messages/:conversationId: the chat list beside the open chat (only the chat on phones). */
export function ConversationPage() {
  const { conversationId = "" } = useParams();
  return <MessagesScreen activeId={conversationId} />;
}

function MessagesScreen({ activeId }: { activeId: string | null }) {
  const { t } = useTranslation();
  const list = usePagedList<Conversation>("conversations", (offset, signal) => messagesApi.list(offset, { signal }));
  useVisibleInterval(list.retry, LIST_REFRESH_MS);
  useEffect(() => {
    if (list.status === "ready") lastList = { items: list.items, total: list.total };
  }, [list.status, list.items, list.total]);

  return (
    <div className="flex-1 bg-slate-50 md:px-5 md:py-6">
      <div className="mx-auto flex h-[calc(100dvh-4rem)] max-w-6xl overflow-hidden bg-white md:h-[calc(100dvh-7rem)] md:rounded-2xl md:border md:border-slate-200 md:shadow-sm">
        <section
          aria-label={t("Chats")}
          className={cn("w-full flex-col border-slate-200 md:flex md:w-80 md:shrink-0 md:border-r", activeId ? "hidden" : "flex")}
        >
          <ChatList list={list} activeId={activeId} />
        </section>
        <section className={cn("min-w-0 flex-1 flex-col", activeId ? "flex" : "hidden md:flex")}>
          {activeId ? (
            <ChatThread key={activeId} conversationId={activeId} onSent={list.retry} />
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center text-slate-500">
              <MessageCircle aria-hidden="true" className="size-12 text-slate-300" />
              <p>{t("Choose a chat to start messaging.")}</p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function ChatList({ list, activeId }: { list: PagedList<Conversation>; activeId: string | null }) {
  const { t } = useTranslation();
  const cached = list.status === "loading" ? lastList : null;
  const items = cached ? cached.items : list.items;
  const total = cached ? cached.total : list.total;
  const ready = list.status === "ready" || cached !== null;
  return (
    <>
      <div className="border-b border-slate-200 px-4 py-4">
        <h1 className="text-xl font-bold tracking-tight">{t("Messages")}</h1>
        <p className="mt-1 text-xs text-slate-500">{t("Talk to garages and other drivers here. Phone numbers and emails are never shown.")}</p>
      </div>
      <div className="flex-1 overflow-y-auto">
        {!ready && list.status === "loading" ? (
          <p role="status" className="p-4 text-slate-500">
            {t("Loading…")}
          </p>
        ) : null}
        {list.status === "error" ? (
          <p role="alert" className="p-4 text-red-800">
            {describeRepairError(list.error)}
          </p>
        ) : null}
        {ready && items.length === 0 ? (
          <p className="p-6 text-center text-sm text-slate-500">
            {t("No messages yet. Open a garage's page or a community post to start a conversation.")}
          </p>
        ) : null}
        {ready && items.length > 0 ? (
          <ul>
            {items.map((c) => (
              <li key={c.id}>
                <ChatRow conversation={c} active={c.id === activeId} />
              </li>
            ))}
          </ul>
        ) : null}
        {list.status === "ready" && items.length < total ? (
          <div className="p-3">
            <Button variant="outline" className="w-full" onClick={() => void list.loadMore()} disabled={list.loadingMore}>
              {t("Show more")}
            </Button>
          </div>
        ) : null}
      </div>
    </>
  );
}

function ChatRow({ conversation: c, active }: { conversation: Conversation; active: boolean }) {
  const { t } = useTranslation();
  // Opening a chat marks it read on the server; show that at once.
  const unread = c.unread && !active;
  return (
    <Link
      to={`/messages/${c.id}`}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 border-b border-slate-100 px-4 py-3 transition-colors hover:bg-slate-50",
        active && "bg-sky-50 hover:bg-sky-50",
      )}
    >
      <Avatar name={c.counterpart.name} kind={c.counterpart.kind} />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-2">
          <span className={cn("truncate", unread ? "font-semibold text-slate-900" : "font-medium text-slate-800")}>
            {unread ? <span className="sr-only">{t("Unread:")} </span> : null}
            {conversationTitle(c)}
          </span>
          {c.last_message_at ? (
            <span className={cn("shrink-0 text-xs", unread ? "font-semibold text-sky-700" : "text-slate-500")}>
              {formatListTime(c.last_message_at)}
            </span>
          ) : null}
        </span>
        <span className="mt-0.5 flex items-center justify-between gap-2">
          <span className={cn("truncate text-sm", unread ? "text-slate-800" : "text-slate-500")}>
            {c.blocked ? t("Blocked") : (c.last_message ?? t("No messages yet"))}
          </span>
          {unread ? <span aria-hidden="true" className="size-2.5 shrink-0 rounded-full bg-sky-600" /> : null}
        </span>
      </span>
    </Link>
  );
}
