import { apiGet, apiPost } from "@/shared/api/client";
import type { Page } from "@/features/garages/api";

type Options = { signal?: AbortSignal };

export type AdminReview = {
  id: string;
  garage_name: string;
  garage_slug: string;
  rating: number;
  comment: string | null;
  author_name: string;
  is_demo: boolean;
  created_at: string;
  hidden_at: string | null;
  hidden_reason: string | null;
};

export const adminReviewsApi = {
  list: (hidden: boolean, offset: number, options?: Options) =>
    apiGet<Page<AdminReview>>(`/admin/reviews?hidden=${hidden}&limit=20&offset=${offset}`, options),
  hide: (id: string, reason: string) => apiPost<AdminReview>(`/admin/reviews/${encodeURIComponent(id)}/hide`, { reason }),
  unhide: (id: string) => apiPost<AdminReview>(`/admin/reviews/${encodeURIComponent(id)}/unhide`),
};
