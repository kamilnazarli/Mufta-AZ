import { apiPost } from "@/shared/api/client";

export type Outcome =
  | "ANSWERED"
  | "NOT_COVERED"
  | "CAR_PROBLEM"
  | "URGENT"
  | "SMALL_TALK"
  | "OFF_TOPIC"
  | "GIBBERISH"
  | "AMBIGUOUS"
  | "ABUSIVE"
  | "COMPLAINT"
  | "PROMPT_INJECTION";

export type Reply = {
  outcome: Outcome;
  /** Set only when the outcome is ANSWERED. */
  answer: string | null;
};

/** An earlier question and what the assistant answered ("" for its fixed texts). */
type PastTurn = { question: string; answer: string };

/** What the API accepts; earlier turns only help it understand follow-up questions. */
const MAX_HISTORY = 3;
const MAX_HISTORY_ANSWER = 2000;

export const assistantApi = {
  ask: (question: string, earlier: PastTurn[]) =>
    apiPost<Reply>("/assistant/ask", {
      question,
      history: earlier
        .slice(-MAX_HISTORY)
        .map((turn) => ({ ...turn, answer: turn.answer.slice(0, MAX_HISTORY_ANSWER) })),
    }),
};
