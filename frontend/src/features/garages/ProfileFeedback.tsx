import { useId, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { CircleAlert, MessageCircleQuestion, Star } from "lucide-react";
import { Link, useLocation } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/features/accounts/authContext";
import { describeError } from "@/features/accounts/errorMessages";
import { FormError } from "@/features/accounts/FormField";
import { cn } from "@/lib/utils";
import { useToast } from "@/shared/ui/toastContext";

import { garagesApi } from "./api";
import type { GarageProfile, Question, Review } from "./api";
import { formatDate, formatRating } from "./format";
import { usePagedList } from "./usePagedList";
import type { PagedList } from "./usePagedList";

/** Matches the server's limits (garages domain). */
export const QUESTION_MIN_LENGTH = 5;
export const QUESTION_MAX_LENGTH = 1000;
export const ANSWER_MAX_LENGTH = 2000;

// ---------------------------------------------------------------- ratings

export function RatingBreakdown({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  const { average, count } = garage.rating;
  if (average === null) {
    return <p className="text-sm text-slate-600">{t("No reviews yet. Reviews come from customers after a completed repair.")}</p>;
  }
  return (
    <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
      <div className="text-center sm:w-36">
        <p className="text-4xl font-bold text-slate-900">{formatRating(average)}</p>
        <Stars rating={Math.round(average)} className="justify-center" />
        <p className="mt-1 text-sm text-slate-500">{t("{{count}} reviews", { count })}</p>
      </div>
      <ul aria-label={t("Reviews by stars")} className="grid flex-1 gap-1.5">
        {[5, 4, 3, 2, 1].map((stars) => {
          const n = garage.rating_breakdown[String(stars)] ?? 0;
          const share = count > 0 ? Math.round((n / count) * 100) : 0;
          return (
            <li key={stars} className="grid grid-cols-[4.5rem_1fr_2rem] items-center gap-3 text-sm">
              <span className="text-slate-600">{t("{{count}} stars", { count: stars })}</span>
              <span aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-slate-100">
                <span className="block h-full rounded-full bg-amber-400" style={{ width: `${share}%` }} />
              </span>
              <span className="text-right text-slate-600">
                {n}
                <span className="sr-only"> {n === 1 ? "review" : "reviews"}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Stars({ rating, className }: { rating: number; className?: string }) {
  return (
    <span className={cn("flex gap-0.5", className)} aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <Star
          key={n}
          className={cn("size-4", n <= rating ? "fill-amber-400 text-amber-400" : "fill-slate-200 text-slate-200")}
        />
      ))}
    </span>
  );
}

// ---------------------------------------------------------------- reviews

export function ReviewsSection({ garage }: { garage: GarageProfile }) {
  const { t } = useTranslation();
  const toast = useToast();
  const reviews = usePagedList<Review>(`reviews:${garage.slug}`, (offset, signal) =>
    garagesApi.reviews(garage.slug, offset, { signal }),
  );

  async function more() {
    if (!(await reviews.loadMore())) {
      toast({ title: t("Could not load more reviews"), tone: "error" });
    }
  }

  return (
    <ListShell list={reviews} what={t("Reviews")} emptyText={t("No reviews yet.")}>
      <ul aria-label={t("Reviews")} className="divide-y divide-slate-100">
        {reviews.items.map((review) => (
          <li key={review.id} className="py-4 first:pt-0">
            <article aria-label={t("Review by {{name}}", { name: review.author_name })}>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Stars rating={review.rating} />
                <span className="sr-only">{t("Rated {{rating}} out of 5", { rating: review.rating })}</span>
                <span className="font-semibold text-slate-900">{review.author_name}</span>
                <time dateTime={review.created_at} className="text-sm text-slate-500">
                  {formatDate(review.created_at)}
                </time>
                {review.is_demo ? (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                    {t("Demo review")}
                  </span>
                ) : null}
              </div>
              {review.comment ? <p className="mt-2 text-slate-700">{review.comment}</p> : null}
            </article>
          </li>
        ))}
      </ul>
      <ShowMore list={reviews} kind="reviews" onClick={() => void more()} />
    </ListShell>
  );
}

// ---------------------------------------------------------------- questions

export function QuestionsSection({ garage, canAnswer }: { garage: GarageProfile; canAnswer: boolean }) {
  const { t } = useTranslation();
  const toast = useToast();
  const questions = usePagedList<Question>(`questions:${garage.slug}`, (offset, signal) =>
    garagesApi.questions(garage.slug, offset, { signal }),
  );

  async function more() {
    if (!(await questions.loadMore())) {
      toast({ title: t("Could not load more questions"), tone: "error" });
    }
  }

  return (
    <div className="grid gap-6">
      <AskQuestion garage={garage} onAsked={questions.prepend} />
      <ListShell
        list={questions}
        what={t("Questions")}
        emptyText={t("No questions yet. Ask the garage about prices, parts or opening hours.")}
      >
        <ul aria-label={t("Questions")} className="divide-y divide-slate-100">
          {questions.items.map((question) => (
            <li key={question.id} className="py-4 first:pt-0">
              <QuestionItem
                garage={garage}
                question={question}
                canAnswer={canAnswer}
                onAnswered={questions.replace}
              />
            </li>
          ))}
        </ul>
        <ShowMore list={questions} kind="questions" onClick={() => void more()} />
      </ListShell>
    </div>
  );
}

function AskQuestion({ garage, onAsked }: { garage: GarageProfile; onAsked: (question: Question) => void }) {
  const { t } = useTranslation();
  const { state } = useAuth();
  const location = useLocation();
  const toast = useToast();
  const id = useId();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  if (state.status !== "authenticated") {
    return (
      <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-700">
        <Link
          to="/login"
          state={{ from: `${location.pathname}${location.search}` }}
          className="font-semibold text-sky-700 underline-offset-2 hover:underline"
        >
          {t("Log in to ask a question")}
        </Link>
      </p>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const question = text.trim();
    if (question.length < QUESTION_MIN_LENGTH) {
      setError(t("Write at least {{count}} characters.", { count: QUESTION_MIN_LENGTH }));
      return;
    }
    setSending(true);
    setError(null);
    try {
      onAsked(await garagesApi.ask(garage.slug, question));
      setText("");
      toast({ title: t("Question posted"), description: t("The garage can answer it on this page.") });
    } catch (err) {
      setError(describeError(err).text);
    } finally {
      setSending(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="grid gap-2" noValidate>
      <Label htmlFor={id}>{t("Ask {{name}} a question", { name: garage.name })}</Label>
      <Textarea
        id={id}
        value={text}
        onChange={(event) => setText(event.target.value)}
        maxLength={QUESTION_MAX_LENGTH}
        rows={3}
        aria-describedby={`${id}-hint`}
        aria-invalid={error ? true : undefined}
        placeholder={t("For example: Do you replace timing belts on a 2015 Toyota Prius?")}
      />
      <p id={`${id}-hint`} className="flex justify-between gap-4 text-xs text-slate-500">
        <span>{t("Questions and answers are public. Do not include phone numbers or other personal details.")}</span>
        <span aria-hidden="true" className="shrink-0">
          {text.length}/{QUESTION_MAX_LENGTH}
        </span>
      </p>
      <FormError message={error} />
      <div>
        <Button type="submit" size="lg" disabled={sending}>
          {sending ? t("Posting…") : t("Post question")}
        </Button>
      </div>
    </form>
  );
}

function QuestionItem({
  garage,
  question,
  canAnswer,
  onAnswered,
}: {
  garage: GarageProfile;
  question: Question;
  canAnswer: boolean;
  onAnswered: (question: Question) => void;
}) {
  const { t } = useTranslation();
  const [answering, setAnswering] = useState(false);

  return (
    <article aria-label={t("Question from {{name}}", { name: question.author_name })} className="grid gap-2">
      <div className="flex gap-2">
        <MessageCircleQuestion className="mt-0.5 size-5 shrink-0 text-sky-600" aria-hidden="true" />
        <div>
          <p className="text-slate-900">{question.question}</p>
          <p className="mt-0.5 text-sm text-slate-500">
            {question.author_name} ·{" "}
            <time dateTime={question.created_at}>{formatDate(question.created_at)}</time>
          </p>
        </div>
      </div>

      {question.answer ? (
        <div className="ml-7 rounded-xl bg-sky-50 px-4 py-3">
          <p className="text-xs font-semibold tracking-wide text-sky-800 uppercase">{t("Answer from {{name}}", { name: garage.name })}</p>
          <p className="mt-1 text-slate-800">{question.answer}</p>
          {question.answered_at ? (
            <p className="mt-1 text-xs text-slate-500">
              <time dateTime={question.answered_at}>{formatDate(question.answered_at)}</time>
            </p>
          ) : null}
        </div>
      ) : (
        <p className="ml-7 text-sm text-slate-500">{t("Not answered yet.")}</p>
      )}

      {canAnswer ? (
        answering ? (
          <AnswerForm
            garage={garage}
            question={question}
            onDone={(answered) => {
              setAnswering(false);
              if (answered) onAnswered(answered);
            }}
          />
        ) : (
          <div className="ml-7">
            <Button variant="outline" size="sm" onClick={() => setAnswering(true)}>
              {question.answer ? t("Edit answer") : t("Answer")}
            </Button>
          </div>
        )
      ) : null}
    </article>
  );
}

function AnswerForm({
  garage,
  question,
  onDone,
}: {
  garage: GarageProfile;
  question: Question;
  onDone: (answered: Question | null) => void;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const id = useId();
  const [text, setText] = useState(question.answer ?? "");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const answer = text.trim();
    if (!answer) {
      setError(t("Write an answer first."));
      return;
    }
    setSending(true);
    setError(null);
    try {
      const answered = await garagesApi.answer(garage.slug, question.id, answer);
      toast({ title: t("Answer posted") });
      onDone(answered);
    } catch (err) {
      setError(describeError(err).text);
      setSending(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="ml-7 grid gap-2" noValidate>
      <Label htmlFor={id}>{t("Your answer as {{name}}", { name: garage.name })}</Label>
      <Textarea
        id={id}
        value={text}
        onChange={(event) => setText(event.target.value)}
        maxLength={ANSWER_MAX_LENGTH}
        rows={3}
        aria-invalid={error ? true : undefined}
      />
      <FormError message={error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={sending}>
          {sending ? t("Posting…") : t("Post answer")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone(null)} disabled={sending}>
          {t("Cancel")}
        </Button>
      </div>
    </form>
  );
}

// ---------------------------------------------------------------- shared

function ListShell<T extends { id: string }>({
  list,
  what,
  emptyText,
  children,
}: {
  list: PagedList<T>;
  what: string;
  emptyText: string;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  if (list.status === "loading") {
    return (
      <div aria-busy="true" aria-label={`Loading ${what.toLowerCase()}`} className="grid gap-3">
        {[0, 1].map((n) => (
          <div key={n} className="h-16 animate-pulse rounded-xl bg-slate-100" />
        ))}
      </div>
    );
  }
  if (list.status === "error") {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
        <CircleAlert className="size-4" aria-hidden="true" />
        <span>
          {t("{{what}} could not be loaded.", { what })} {describeError(list.error).text}
        </span>
        <Button variant="outline" size="sm" onClick={list.retry}>
          {t("Try again")}
        </Button>
      </div>
    );
  }
  if (list.items.length === 0) return <p className="text-sm text-slate-600">{emptyText}</p>;
  return <>{children}</>;
}

function ShowMore<T extends { id: string }>({
  list,
  kind,
  onClick,
}: {
  list: PagedList<T>;
  kind: "reviews" | "questions";
  onClick: () => void;
}) {
  const { t } = useTranslation();
  const left = list.total - list.items.length;
  if (left <= 0) return null;
  return (
    <Button variant="outline" className="mt-2" onClick={onClick} disabled={list.loadingMore}>
      {list.loadingMore
        ? t("Loading…")
        : kind === "reviews"
          ? t("Show more reviews ({{count}} left)", { count: left })
          : t("Show more questions ({{count}} left)", { count: left })}
    </Button>
  );
}
