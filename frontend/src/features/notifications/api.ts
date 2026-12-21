import { apiGet, apiPost } from "@/shared/api/client";
import type { Page } from "@/features/garages/api";

type Options = { signal?: AbortSignal };

export type NotificationKind =
  | "REQUEST_RECEIVED"
  | "OFFER_RECEIVED"
  | "BOOKING_STATUS"
  | "PROGRESS_POSTED"
  | "EXTRA_WORK_PROPOSED"
  | "EXTRA_WORK_DECIDED"
  | "REVIEW_RECEIVED"
  | "MESSAGE_RECEIVED"
  | "POST_COMMENTED"
  | "CONTACT_BLOCKED";

/** Ids and labels the server sends so the client can word and link a notification. */
export type NotificationPayload = Partial<{
  request_id: string;
  booking_id: string;
  garage_id: string;
  conversation_id: string;
  post_id: string;
  title: string;
  garage_name: string;
  sender_name: string;
  status: string;
  approved: boolean;
  rating: number;
  /** CONTACT_BLOCKED (admins only): where it was written and which kinds were found. */
  place: string;
  kinds: string[];
  user_id: string;
}>;

export type AppNotification = {
  id: string;
  kind: NotificationKind;
  payload: NotificationPayload;
  read: boolean;
  created_at: string;
};

export const notificationsApi = {
  list: (offset: number, options?: Options) =>
    apiGet<Page<AppNotification>>(`/notifications?limit=20&offset=${offset}`, options),
  unreadCount: (options?: Options) => apiGet<{ unread: number }>("/notifications/unread-count", options),
  markRead: (id: string) => apiPost<void>(`/notifications/${encodeURIComponent(id)}/read`),
  markAllRead: () => apiPost<void>("/notifications/read-all"),
};
