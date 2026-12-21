import { apiGet, apiPatch, apiPost, apiPut } from "@/shared/api/client";
import type { Page } from "@/features/garages/api";
import type { Photo } from "@/features/repairs/api";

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

// --- Garages (admin) ------------------------------------------------------------------

export type VerificationStatus = "PENDING" | "VERIFIED" | "SUSPENDED";

export type AdminGarage = {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  address_line: string;
  city: string;
  district: string | null;
  latitude: number;
  longitude: number;
  service_radius_km: number;
  verification_status: VerificationStatus;
  is_demo: boolean;
  is_accepting_requests: boolean;
  created_at: string;
  category_codes: string[];
  members: { user_id: string; full_name: string; role: string }[];
  photos: Photo[];
};

export type NewGarage = {
  name: string;
  description?: string;
  phone?: string;
  email?: string;
  address_line: string;
  city: string;
  district?: string;
  latitude: number;
  longitude: number;
  owner: { email: string; full_name: string; password: string };
};

export type GarageFilter = { q: string; status: VerificationStatus | ""; includeDemo: boolean };

function query(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

const garagePath = (id: string) => `/admin/garages/${encodeURIComponent(id)}`;

export const adminGaragesApi = {
  list: (filter: GarageFilter, offset: number, options?: Options) =>
    apiGet<Page<AdminGarage>>(
      `/admin/garages?${query({
        q: filter.q.trim(),
        status: filter.status,
        include_demo: filter.includeDemo || undefined,
        limit: 20,
        offset,
      })}`,
      options,
    ),
  get: (id: string, options?: Options) => apiGet<AdminGarage>(garagePath(id), options),
  create: (body: NewGarage) => apiPost<AdminGarage>("/admin/garages", body),
  verify: (id: string) => apiPost<AdminGarage>(`${garagePath(id)}/verify`),
  suspend: (id: string, reason: string) => apiPost<AdminGarage>(`${garagePath(id)}/suspend`, { reason }),
  removePhoto: (id: string, photoId: string, reason: string) =>
    apiPost<AdminGarage>(`${garagePath(id)}/photos/${encodeURIComponent(photoId)}/remove`, { reason }),
  setServices: (id: string, categoryCodes: string[], radiusKm: number) =>
    apiPut<AdminGarage>(`${garagePath(id)}/services`, { category_codes: categoryCodes, service_radius_km: radiusKm }),
};

// --- Users (admin) --------------------------------------------------------------------

export type Role = "CUSTOMER" | "GARAGE_STAFF" | "ADMIN";

export type AdminUser = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  preferred_language: string;
  is_active: boolean;
  created_at: string;
  last_seen_at: string | null;
};

export type UserFilter = { q: string; role: Role | ""; active: "" | "true" | "false" };

const userPath = (id: string) => `/admin/users/${encodeURIComponent(id)}`;

export const adminUsersApi = {
  list: (filter: UserFilter, offset: number, options?: Options) =>
    apiGet<Page<AdminUser>>(
      `/admin/users?${query({ q: filter.q.trim(), role: filter.role, active: filter.active, limit: 20, offset })}`,
      options,
    ),
  disable: (id: string, reason: string) => apiPost<AdminUser>(`${userPath(id)}/disable`, { reason }),
  enable: (id: string) => apiPost<AdminUser>(`${userPath(id)}/enable`),
};

// --- Audit log ------------------------------------------------------------------------

export type AuditEntityType = "garage" | "user" | "review" | "community_report" | "dispute" | "service_category" | "kb_article";

export type AuditEntry = {
  id: string;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: AuditEntityType;
  entity_id: string;
  details: Record<string, unknown>;
  created_at: string;
};

export type AuditFilter = { entityType?: AuditEntityType | ""; entityId?: string };

export const auditApi = {
  list: (filter: AuditFilter, offset: number, options?: Options) =>
    apiGet<Page<AuditEntry>>(
      `/admin/audit-log?${query({ entity_type: filter.entityType, entity_id: filter.entityId, limit: 20, offset })}`,
      options,
    ),
};

// --- Service categories (admin) -------------------------------------------------------

export type AdminCategory = {
  id: string;
  code: string;
  name_en: string;
  name_az: string;
  position: number;
  is_active: boolean;
  garage_count: number;
  open_request_count: number;
};

export type NewCategory = { code: string; name_en: string; name_az: string };
export type CategoryChanges = { name_en?: string; name_az?: string; position?: number };

const categoryPath = (id: string) => `/admin/service-categories/${encodeURIComponent(id)}`;

export const adminCategoriesApi = {
  list: (options?: Options) => apiGet<AdminCategory[]>("/admin/service-categories", options),
  create: (body: NewCategory) => apiPost<AdminCategory>("/admin/service-categories", body),
  update: (id: string, changes: CategoryChanges) => apiPatch<AdminCategory>(categoryPath(id), changes),
  hide: (id: string) => apiPost<AdminCategory>(`${categoryPath(id)}/hide`),
  show: (id: string) => apiPost<AdminCategory>(`${categoryPath(id)}/show`),
};

// --- Help articles (admin) ------------------------------------------------------------

export type ArticleStatus = "DRAFT" | "PUBLISHED" | "ARCHIVED";

export type ArticleText = { question: string; answer: string; variants: string[] };

export type AdminArticle = ArticleText & {
  id: string;
  status: ArticleStatus;
  updated_at: string;
  published_at: string | null;
};

const articlePath = (id: string) => `/admin/kb-articles/${encodeURIComponent(id)}`;

export const adminArticlesApi = {
  list: (status: ArticleStatus, offset: number, options?: Options) =>
    apiGet<Page<AdminArticle>>(`/admin/kb-articles?status=${status}&limit=20&offset=${offset}`, options),
  create: (body: ArticleText) => apiPost<AdminArticle>("/admin/kb-articles", body),
  update: (id: string, body: ArticleText) => apiPut<AdminArticle>(articlePath(id), body),
  publish: (id: string) => apiPost<AdminArticle>(`${articlePath(id)}/publish`),
  archive: (id: string) => apiPost<AdminArticle>(`${articlePath(id)}/archive`),
};
