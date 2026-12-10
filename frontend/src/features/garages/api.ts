import { apiDelete, apiGet, apiPost, apiPut } from "@/shared/api/client";
import type { LatLon } from "@/shared/map/azerbaijan";

/** Money from the API: a decimal string, never a float. */
export type Money = { amount: string; currency: "AZN" };

export type Page<T> = { items: T[]; total: number; limit: number; offset: number };

export type ServiceCategory = { id: string; code: string; name_en: string; name_az: string };

export type City = { city: string; garage_count: number };

export type Photo = { url: string; alt: string };

export type Rating = { average: number | null; count: number };

export type GarageCard = {
  id: string;
  slug: string;
  name: string;
  address_line: string;
  city: string;
  district: string | null;
  latitude: number;
  longitude: number;
  phone: string | null;
  /** A fictional garage for development: always labelled as such. */
  is_demo: boolean;
  is_verified: boolean;
  cover_photo: Photo | null;
  rating: Rating;
  distance_km: number | null;
  services: ServiceCategory[];
  starting_price: Money | null;
  /** Baku time; null when the garage has not listed its hours. */
  is_open_now: boolean | null;
};

export type ServicePrice = { category: ServiceCategory; starting_price: Money | null };

export type WorkingHours = { weekday: number; opens_at: string; closes_at: string };

export type GarageProfile = GarageCard & {
  description: string | null;
  email: string | null;
  website: string | null;
  is_accepting_requests: boolean;
  photos: Photo[];
  service_prices: ServicePrice[];
  working_hours: WorkingHours[];
  rating_breakdown: Record<string, number>;
};

export type Review = {
  id: string;
  rating: number;
  comment: string | null;
  author_name: string;
  is_demo: boolean;
  created_at: string;
};

export type Question = {
  id: string;
  question: string;
  author_name: string;
  created_at: string;
  answer: string | null;
  answered_at: string | null;
};

export type Membership = { garage_id: string; slug: string; name: string; role: string };

export type SortOrder = "rating" | "price" | "distance";

export type GarageQuery = {
  q?: string;
  city?: string;
  category?: string;
  minRating?: number;
  sort: SortOrder;
  origin?: LatLon | null;
  limit: number;
  offset: number;
};

/** Query string for GET /garages. The location is sent only to compute distances. */
export function garageQueryString(query: GarageQuery): string {
  const params = new URLSearchParams();
  if (query.q) params.set("q", query.q);
  if (query.city) params.set("city", query.city);
  if (query.category) params.set("category", query.category);
  if (query.minRating) params.set("min_rating", String(query.minRating));
  params.set("sort", query.sort);
  if (query.origin) {
    params.set("lat", query.origin.lat.toFixed(5));
    params.set("lon", query.origin.lon.toFixed(5));
  }
  params.set("limit", String(query.limit));
  params.set("offset", String(query.offset));
  return params.toString();
}

type Options = { signal?: AbortSignal };

export const garagesApi = {
  categories: (options?: Options) => apiGet<ServiceCategory[]>("/service-categories", options),
  cities: (options?: Options) => apiGet<City[]>("/garages/cities", options),
  list: (query: GarageQuery, options?: Options) =>
    apiGet<Page<GarageCard>>(`/garages?${garageQueryString(query)}`, options),
  profile: (slug: string, origin: LatLon | null, options?: Options) => {
    const params = origin
      ? `?${new URLSearchParams({ lat: origin.lat.toFixed(5), lon: origin.lon.toFixed(5) })}`
      : "";
    return apiGet<GarageProfile>(`/garages/${encodeURIComponent(slug)}${params}`, options);
  },
  reviews: (slug: string, offset: number, options?: Options) =>
    apiGet<Page<Review>>(
      `/garages/${encodeURIComponent(slug)}/reviews?limit=10&offset=${offset}`,
      options,
    ),
  questions: (slug: string, offset: number, options?: Options) =>
    apiGet<Page<Question>>(
      `/garages/${encodeURIComponent(slug)}/questions?limit=10&offset=${offset}`,
      options,
    ),
  ask: (slug: string, question: string) =>
    apiPost<Question>(`/garages/${encodeURIComponent(slug)}/questions`, { question }),
  answer: (slug: string, questionId: string, answer: string) =>
    apiPost<Question>(
      `/garages/${encodeURIComponent(slug)}/questions/${encodeURIComponent(questionId)}/answer`,
      { answer },
    ),
  /** IDs of the logged-in user's saved garages (first 100 are enough to mark cards). */
  savedIds: async (options?: Options) => {
    const page = await apiGet<Page<GarageCard>>("/users/me/saved-garages?limit=100", options);
    return new Set(page.items.map((garage) => garage.id));
  },
  save: (garageId: string) => apiPut<void>(`/users/me/saved-garages/${garageId}`),
  unsave: (garageId: string) => apiDelete<void>(`/users/me/saved-garages/${garageId}`),
  myGarages: (options?: Options) => apiGet<Membership[]>("/users/me/garages", options),
};
