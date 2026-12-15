import { apiGet, apiPost } from "@/shared/api/client";
import type { Page } from "@/features/garages/api";

type Options = { signal?: AbortSignal };
const enc = encodeURIComponent;

export type ChatMessage = { id: string; body: string; sent_by_me: boolean; sender_name: string; created_at: string };

export type Conversation = {
  id: string;
  counterpart: { kind: "GARAGE" | "USER"; name: string; garage_slug: string | null };
  /** Set when you answer for this garage. */
  as_garage: string | null;
  last_message: string | null;
  last_message_at: string | null;
  unread: boolean;
  blocked: boolean;
  blocked_by_me: boolean;
};

/** `messages` is the latest page, oldest first; `has_earlier` means older ones exist. */
export type ConversationDetail = Conversation & { messages: ChatMessage[]; has_earlier: boolean };
export type MessagePage = { messages: ChatMessage[]; has_earlier: boolean };

/** Exactly one: a garage, or the community post or comment whose author you write to. */
export type ConversationTarget = { garage_id: string } | { via_post_id: string } | { via_comment_id: string };

export const messagesApi = {
  list: (offset: number, options?: Options) =>
    apiGet<Page<Conversation>>(`/conversations?limit=20&offset=${offset}`, options),
  start: (target: ConversationTarget) => apiPost<Conversation>("/conversations", target),
  open: (id: string, options?: Options) => apiGet<ConversationDetail>(`/conversations/${enc(id)}`, options),
  earlier: (id: string, beforeId: string) =>
    apiGet<MessagePage>(`/conversations/${enc(id)}/messages?before=${enc(beforeId)}`),
  send: (id: string, body: string) => apiPost<ConversationDetail>(`/conversations/${enc(id)}/messages`, { body }),
  block: (id: string, blocked: boolean) =>
    apiPost<Conversation>(`/conversations/${enc(id)}/${blocked ? "block" : "unblock"}`),
};
