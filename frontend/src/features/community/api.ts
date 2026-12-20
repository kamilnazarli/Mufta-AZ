import { apiDelete, apiGet, apiPost, apiPut } from "@/shared/api/client";
import type { Page, ServiceCategory } from "@/features/garages/api";

type Options = { signal?: AbortSignal };
const enc = encodeURIComponent;

export type AuthorRole = "CUSTOMER" | "GARAGE_STAFF";

export type Post = {
  id: string;
  title: string;
  excerpt: string;
  category: ServiceCategory | null;
  car_make: string | null;
  car_model: string | null;
  car_year: number | null;
  author_name: string;
  author_role: AuthorRole;
  created_at: string;
  like_count: number;
  comment_count: number;
  liked_by_me: boolean;
  is_mine: boolean;
};

export type Comment = {
  id: string;
  author_name: string;
  author_role: AuthorRole;
  body: string;
  created_at: string;
  is_mine: boolean;
};

export type PostDetail = Post & { body: string; comments: Comment[] };

export type PostInput = {
  category_id: string;
  title: string;
  body: string;
  car_make: string | null;
  car_model: string | null;
  car_year: number | null;
};

export type ReportAction = "HIDE" | "DISMISS";

export type CommunityReport = {
  id: string;
  reason: string;
  reporter_name: string;
  status: "OPEN" | "RESOLVED";
  created_at: string;
  resolution: ReportAction | null;
  resolved_at: string | null;
  content: {
    kind: "POST" | "COMMENT";
    post_id: string;
    comment_id: string | null;
    title: string;
    text: string;
    author_name: string;
    hidden: boolean;
    deleted_by_author: boolean;
  };
};

export const communityApi = {
  posts: (offset: number, filter: { categoryId: string; q: string }, options?: Options) => {
    const params = new URLSearchParams({ limit: "20", offset: String(offset) });
    if (filter.categoryId) params.set("category_id", filter.categoryId);
    if (filter.q.trim()) params.set("q", filter.q.trim());
    return apiGet<Page<Post>>(`/community/posts?${params}`, options);
  },
  post: (id: string, options?: Options) => apiGet<PostDetail>(`/community/posts/${enc(id)}`, options),
  create: (input: PostInput) => apiPost<PostDetail>("/community/posts", input),
  comments: (postId: string, offset: number) =>
    apiGet<Page<Comment>>(`/community/posts/${enc(postId)}/comments?limit=100&offset=${offset}`),
  comment: (postId: string, body: string) => apiPost<PostDetail>(`/community/posts/${enc(postId)}/comments`, { body }),
  like: (postId: string, liked: boolean) =>
    liked ? apiPut<Post>(`/community/posts/${enc(postId)}/like`) : apiDelete<Post>(`/community/posts/${enc(postId)}/like`),
  deletePost: (postId: string) => apiDelete<void>(`/community/posts/${enc(postId)}`),
  deleteComment: (commentId: string) => apiDelete<void>(`/community/comments/${enc(commentId)}`),
  reportPost: (postId: string, reason: string) =>
    apiPost<{ created: boolean }>(`/community/posts/${enc(postId)}/report`, { reason }),
  reportComment: (commentId: string, reason: string) =>
    apiPost<{ created: boolean }>(`/community/comments/${enc(commentId)}/report`, { reason }),
  reports: (status: "OPEN" | "RESOLVED", offset: number, options?: Options) =>
    apiGet<Page<CommunityReport>>(`/admin/community-reports?status=${status}&limit=20&offset=${offset}`, options),
  resolve: (reportId: string, action: ReportAction, note: string) =>
    apiPost<CommunityReport>(`/admin/community-reports/${enc(reportId)}/resolve`, { action, note }),
  deleteReport: (reportId: string) => apiDelete<void>(`/admin/community-reports/${enc(reportId)}`),
  unhide: (reportId: string) => apiPost<CommunityReport>(`/admin/community-reports/${enc(reportId)}/unhide`),
};
