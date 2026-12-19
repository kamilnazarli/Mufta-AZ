import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { MessageCircle, SendHorizontal, X } from "lucide-react";
import { Dialog } from "radix-ui";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { describeError } from "@/features/accounts/errorMessages";
import { FormError } from "@/features/accounts/FormField";
import { i18n, N_ } from "@/i18n";
import { cn } from "@/lib/utils";
import { ApiError } from "@/shared/api/client";

import { assistantApi } from "./api";
import type { Outcome, Reply } from "./api";

type Turn = { id: number; question: string; reply: Reply | null };

const ERRORS: Record<string, string> = {
  rate_limited: N_("You have asked many questions recently. Please try again later."),
  assistant_busy: N_("The assistant has answered many questions today. Please try again tomorrow."),
  assistant_unavailable: N_("The assistant is not available right now. Please try again later."),
};

function describeAskError(error: unknown): string {
  const known = error instanceof ApiError ? ERRORS[error.code] : undefined;
  return known ? i18n.t(known) : describeError(error).text;
}

/** Fixed texts: for these outcomes nothing written by the AI is shown. */
const FIXED: Record<Exclude<Outcome, "ANSWERED">, string> = {
  SMALL_TALK: N_("Happy to help! Ask me anything about how Mufta.az works."),
  GIBBERISH: N_("Sorry, I did not quite understand your message. Please write your question more clearly. I can help you with Mufta.az services."),
  AMBIGUOUS: N_("Please tell me what exactly you mean. Is it about creating a repair request, getting price quotes or choosing a garage?"),
  ABUSIVE: N_("I am here to help you. Let's solve your question or problem together."),
  COMPLAINT: N_("I am sorry about that. If it is about a garage, you can write to it on the site; if you do not agree with a finished repair, you can open a dispute in your booking instead of confirming it. If something on the site is not clear, tell me what you want to do."),
  PROMPT_INJECTION: N_("I cannot share internal instructions or confidential information. I can answer your questions about Mufta.az services."),
  OFF_TOPIC: N_("This question is not directly related to Mufta.az services. I can help you with car repair, choosing a garage, price quotes and booking."),
  NOT_COVERED: N_("I have no confirmed information about this. If it is about a particular garage, please ask the garage itself."),
  CAR_PROBLEM: N_("I cannot tell what is wrong with a car or what a repair costs. Send a repair request and garages will answer with offers."),
  URGENT: N_("This may be dangerous. Stop driving as soon as it is safe, switch off the engine and get professional help. If there is fire or someone is in danger, call 112."),
};

/**
 * The help assistant: a round button on every page that opens a small chat.
 * The conversation lives in memory only, so it survives moving between pages
 * but not a reload. The page behind stays usable. `firstName` is only shown
 * here, never sent to the assistant.
 */
export function ChatWidget({ firstName }: { firstName?: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const busy = turns.at(-1)?.reply === null;

  useEffect(() => {
    if (open && log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [open, turns, error]);

  async function send() {
    const question = text.trim();
    if (busy || question.length < 2) return;
    const id = turns.length;
    setTurns([...turns, { id, question, reply: null }]);
    setText("");
    setError(null);
    try {
      const reply = await assistantApi.ask(
        question,
        turns.map((turn) => ({ question: turn.question, answer: turn.reply?.answer ?? "" })),
      );
      setTurns([...turns, { id, question, reply }]);
    } catch (err) {
      // Give the question back so it can be sent again.
      setTurns(turns);
      setText((typed) => typed || question);
      setError(describeAskError(err));
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void send();
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={setOpen} modal={false}>
      <Dialog.Trigger asChild>
        <Button
          aria-label={open ? t("Close the help chat") : t("Open the help chat")}
          className="fixed right-4 bottom-4 z-40 size-14 rounded-full shadow-lg [&_svg]:size-6!"
        >
          {open ? <X aria-hidden="true" /> : <MessageCircle aria-hidden="true" />}
        </Button>
      </Dialog.Trigger>
      <Dialog.Content
        aria-describedby={undefined}
        onInteractOutside={(event) => event.preventDefault()}
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          input.current?.focus();
        }}
        className="fixed right-4 bottom-22 z-40 flex h-[min(38rem,calc(100dvh-7rem))] w-[calc(100vw-2rem)] max-w-96 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl data-open:animate-in data-open:fade-in-0 data-open:slide-in-from-bottom-4"
      >
        <header className="flex items-center justify-between gap-2 bg-navy-950 py-3 pr-2 pl-4 text-white">
          <Dialog.Title className="font-semibold">{t("Mufta.az assistant")}</Dialog.Title>
          <Dialog.Close asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("Close")}
              className="text-slate-200 hover:bg-white/10 hover:text-white"
            >
              <X aria-hidden="true" />
            </Button>
          </Dialog.Close>
        </header>
        <div
          ref={log}
          role="log"
          aria-label={t("Conversation")}
          tabIndex={0}
          className="flex flex-1 flex-col gap-3 overflow-y-auto overscroll-contain bg-slate-50 p-4 text-sm"
        >
          <Bubble>
            {firstName ? t("Hi, {{name}}! How can I help you?", { name: firstName }) : t("Hi! How can I help you?")}
          </Bubble>
          {turns.map((turn) => (
            <div key={turn.id} className="contents">
              <Bubble mine>{turn.question}</Bubble>
              {turn.reply ? (
                <Answer reply={turn.reply} onNavigate={() => setOpen(false)} />
              ) : (
                <Bubble>
                  <span className="animate-pulse text-slate-600">{t("Looking for an answer…")}</span>
                </Bubble>
              )}
            </div>
          ))}
        </div>
        <form onSubmit={onSubmit} className="grid gap-2 border-t border-slate-200 p-3">
          <FormError message={error} />
          <div className="flex items-end gap-2">
            <Textarea
              ref={input}
              aria-label={t("Your question")}
              placeholder={t("Write a question…")}
              rows={1}
              maxLength={500}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKeyDown}
              className="max-h-28 min-h-10 flex-1 resize-none"
            />
            <Button type="submit" aria-label={t("Send")} disabled={busy || text.trim().length < 2} className="size-10 shrink-0 rounded-full">
              <SendHorizontal aria-hidden="true" />
            </Button>
          </div>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}

function Bubble({ mine = false, tone, children }: { mine?: boolean; tone?: "danger"; children: ReactNode }) {
  return (
    <div
      className={cn(
        "max-w-[85%] rounded-2xl px-3.5 py-2.5 break-words whitespace-pre-line",
        mine
          ? "self-end rounded-br-sm bg-primary text-primary-foreground"
          : "self-start rounded-bl-sm border border-slate-200 bg-white text-slate-900",
        tone === "danger" && "border-red-300 bg-red-50 text-red-900",
      )}
    >
      {children}
    </div>
  );
}

function Answer({ reply, onNavigate }: { reply: Reply; onNavigate: () => void }) {
  const { t } = useTranslation();
  if (reply.outcome !== "ANSWERED") {
    return (
      <Bubble tone={reply.outcome === "URGENT" ? "danger" : undefined}>
        <p>{t(FIXED[reply.outcome])}</p>
        {reply.outcome === "CAR_PROBLEM" ? (
          <Link to="/requests/new" onClick={onNavigate} className="mt-2 inline-block font-medium text-sky-800 underline">
            {t("New repair request")}
          </Link>
        ) : null}
      </Bubble>
    );
  }
  return <Bubble>{reply.answer}</Bubble>;
}
