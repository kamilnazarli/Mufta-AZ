import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { ArrowLeft, Ban, SendHorizontal, ShieldCheck } from "lucide-react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { refreshBell } from "@/features/notifications/refreshBell";
import { describeRepairError } from "@/features/repairs/errors";
import { Loaded } from "@/features/repairs/ui";
import { cn } from "@/lib/utils";
import { ApiError } from "@/shared/api/client";
import { useResource } from "@/shared/api/useResource";

import { messagesApi } from "./api";
import type { ChatMessage, ConversationDetail } from "./api";
import { bakuDay, conversationTitle, formatClock, formatDayHeading } from "./chatFormat";
import { Avatar } from "./parts";
import { useVisibleInterval } from "./useVisibleInterval";

const REFRESH_MS = 5_000;

/** One open chat. Refreshes every 5 seconds while the tab is visible. */
export function ChatThread({ conversationId, onSent }: { conversationId: string; onSent: () => void }) {
  const conversation = useResource(`conversation:${conversationId}`, (signal) => messagesApi.open(conversationId, { signal }));
  useVisibleInterval(conversation.reload, REFRESH_MS);
  return (
    <Loaded resource={conversation}>
      {(data) => <Thread conversation={data} onChange={conversation.set} onSent={onSent} />}
    </Loaded>
  );
}

type Pending = { id: string; body: string };
type Problem = { text: string; found: string[] };

/** The contact details the server found in a refused message, as written. */
function foundContacts(error: unknown): string[] {
  if (!(error instanceof ApiError) || error.code !== "contact_info_not_allowed") return [];
  return error.details.flatMap((d) =>
    typeof d === "object" && d !== null && "text" in d && typeof d.text === "string" ? [d.text] : [],
  );
}

function Thread({
  conversation,
  onChange,
  onSent,
}: {
  conversation: ConversationDetail;
  onChange: (c: ConversationDetail) => void;
  onSent: () => void;
}) {
  const { t } = useTranslation();
  const [body, setBody] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  // Older pages loaded on request. The refresh only replaces the latest page.
  // shortcut: if more than a page of new messages arrives after older pages were loaded,
  // the messages between them are skipped until the chat is reopened; rate limits make it unlikely.
  const [older, setOlder] = useState<{ messages: ChatMessage[]; hasEarlier: boolean } | null>(null);
  const [loadingEarlier, setLoadingEarlier] = useState(false);
  const latestIds = new Set(conversation.messages.map((m) => m.id));
  const messages = [...(older?.messages.filter((m) => !latestIds.has(m.id)) ?? []), ...conversation.messages];
  const hasEarlier = older ? older.hasEarlier : conversation.has_earlier;
  const lastId = conversation.messages.at(-1)?.id;

  // Keyed on the newest message (and the one being sent), so loading older ones does not jump.
  // Braces matter: newer browsers return a Promise from scrollIntoView, and React
  // would treat a returned value as a cleanup function and crash calling it.
  useEffect(() => {
    const box = scroller.current;
    if (box) box.scrollTop = box.scrollHeight;
    box?.lastElementChild?.scrollIntoView?.({ block: "end" });
  }, [lastId, pending]);

  // Opening a chat (and each refresh) marks its notifications read on the server.
  useEffect(() => refreshBell(), [lastId]);

  async function loadEarlier() {
    const first = messages[0];
    if (!first) return;
    setLoadingEarlier(true);
    setProblem(null);
    try {
      const page = await messagesApi.earlier(conversation.id, first.id);
      setOlder((current) => ({ messages: [...page.messages, ...(current?.messages ?? [])], hasEarlier: page.has_earlier }));
    } catch (err) {
      setProblem({ text: describeRepairError(err), found: [] });
    } finally {
      setLoadingEarlier(false);
    }
  }

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const text = body.trim();
    if (!text || pending) return;
    // Shown at once, greyed out, until the server answers.
    setPending({ id: `pending-${Date.now()}`, body: text });
    setBody("");
    setProblem(null);
    try {
      onChange(await messagesApi.send(conversation.id, text));
      onSent();
    } catch (err) {
      // Nothing was sent: give the text back so it can be fixed and sent again.
      setBody(text);
      setProblem({ text: describeRepairError(err), found: foundContacts(err) });
    } finally {
      setPending(null);
      input.current?.focus();
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter starts a new line; never while an input method is composing.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  }

  async function toggleBlock() {
    setProblem(null);
    try {
      const updated = await messagesApi.block(conversation.id, !conversation.blocked);
      onChange({ ...conversation, ...updated });
    } catch (err) {
      setProblem({ text: describeRepairError(err), found: [] });
    }
  }

  const { counterpart } = conversation;
  const title = conversationTitle(conversation);
  return (
    <>
      <header className="flex items-center gap-3 border-b border-slate-200 px-3 py-2.5 md:px-5">
        <Link to="/messages" className="rounded-full p-1.5 text-slate-600 hover:bg-slate-100 md:hidden" aria-label={t("Messages")}>
          <ArrowLeft aria-hidden="true" className="size-5" />
        </Link>
        <Avatar name={counterpart.name} kind={counterpart.kind} size="sm" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate font-semibold">{title}</h1>
          {counterpart.garage_slug ? (
            <Link to={`/garages/${counterpart.garage_slug}`} className="text-xs text-sky-700 underline-offset-4 hover:underline">
              {t("View the garage's page")}
            </Link>
          ) : conversation.as_garage ? (
            <p className="truncate text-xs text-slate-500">
              {t("You answer for {{garage}}; the other staff see this conversation too.", { garage: conversation.as_garage })}
            </p>
          ) : null}
        </div>
        {!conversation.blocked || conversation.blocked_by_me ? (
          <Button variant="ghost" size="sm" className="text-slate-600" onClick={() => void toggleBlock()}>
            <Ban aria-hidden="true" data-icon="inline-start" />
            {conversation.blocked ? t("Unblock") : t("Block")}
          </Button>
        ) : null}
      </header>

      <div ref={scroller} className="flex-1 overflow-y-auto bg-slate-50 px-3 py-4 md:px-6">
        <p className="mx-auto mb-4 flex max-w-md items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
          <ShieldCheck aria-hidden="true" className="mt-px size-4 shrink-0" />
          {t("For your safety, keep contact on Mufta. Phone numbers, emails, links and addresses can't be sent in chats.")}
        </p>
        {hasEarlier ? (
          <div className="mb-3 text-center">
            <Button variant="outline" size="sm" onClick={() => void loadEarlier()} disabled={loadingEarlier}>
              {loadingEarlier ? t("Loading…") : t("Show earlier messages")}
            </Button>
          </div>
        ) : null}
        {messages.length === 0 && !pending ? <p className="py-10 text-center text-slate-500">{t("No messages yet. Say hello.")}</p> : null}
        <ol className="flex flex-col" aria-label={t("Messages")}>
          {messages.map((m, i) => {
            const previous = messages[i - 1];
            const newDay = !previous || bakuDay(previous.created_at) !== bakuDay(m.created_at);
            const sameSender = !newDay && previous?.sent_by_me === m.sent_by_me;
            return (
              <li key={m.id} className={cn(sameSender ? "mt-1" : "mt-3")}>
                {newDay ? (
                  <p className="my-3 text-center">
                    <span className="rounded-full bg-white px-3 py-1 text-xs text-slate-500 shadow-sm">{formatDayHeading(m.created_at)}</span>
                  </p>
                ) : null}
                <Bubble mine={m.sent_by_me} who={m.sent_by_me ? t("You") : m.sender_name} body={m.body} time={formatClock(m.created_at)} />
              </li>
            );
          })}
          {pending ? (
            <li className="mt-1" aria-live="polite">
              <Bubble mine who={t("You")} body={pending.body} time={t("Sending…")} sending />
            </li>
          ) : null}
        </ol>
      </div>

      {problem ? (
        <div role="alert" className="border-t border-red-200 bg-red-50 px-4 py-2 text-sm text-red-800">
          <p>{problem.text}</p>
          {problem.found.length > 0 ? (
            <p className="mt-1">
              {t("Found:")}{" "}
              {problem.found.map((text, i) => (
                <mark key={i} className="mr-1 rounded bg-red-200 px-1 text-red-900">
                  {text}
                </mark>
              ))}
            </p>
          ) : null}
        </div>
      ) : null}

      {conversation.blocked ? (
        <p role="status" className="border-t border-slate-200 bg-slate-100 p-4 text-center text-sm text-slate-700">
          {conversation.blocked_by_me ? t("You blocked this conversation. Unblock it to write again.") : t("This conversation is blocked.")}
        </p>
      ) : (
        // Right padding keeps the send button clear of the round help-chat button on small screens.
        <form onSubmit={(e) => void send(e)} className="flex items-end gap-2 border-t border-slate-200 bg-white px-3 py-3 pr-20 md:px-4 xl:pr-4">
          <label htmlFor="chat-input" className="sr-only">
            {t("Your message")}
          </label>
          <Textarea
            id="chat-input"
            ref={input}
            rows={1}
            maxLength={2000}
            value={body}
            placeholder={t("Write a message…")}
            onChange={(e) => setBody(e.target.value)}
            onKeyDown={onKeyDown}
            aria-invalid={problem && problem.found.length > 0 ? true : undefined}
            className="max-h-36 min-h-11 resize-none rounded-2xl bg-slate-50 px-4 py-2.5"
          />
          <Button type="submit" size="icon" className="size-11 shrink-0 rounded-full" disabled={!body.trim() || pending !== null} aria-label={t("Send")}>
            <SendHorizontal aria-hidden="true" />
          </Button>
        </form>
      )}
    </>
  );
}

function Bubble({ mine, who, body, time, sending = false }: { mine: boolean; who: string; body: string; time: string; sending?: boolean }) {
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[85%] rounded-2xl px-3.5 py-2 shadow-sm md:max-w-[70%]",
          mine ? "rounded-br-md bg-sky-600 text-white" : "rounded-bl-md bg-white text-slate-900",
          sending && "opacity-60",
        )}
      >
        <p className="sr-only">{who}:</p>
        <p className="break-words whitespace-pre-line">{body}</p>
        <p className={cn("mt-0.5 text-right text-[11px] leading-none", mine ? "text-sky-100" : "text-slate-400")}>{time}</p>
      </div>
    </div>
  );
}
