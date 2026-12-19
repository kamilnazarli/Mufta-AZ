import type { Photo } from "@/features/repairs/api";
import { apiDelete, apiGet, apiPatch, apiPut, apiUpload } from "@/shared/api/client";

import type { ServicePrice, WorkingHours } from "./api";

/** The garage's own profile as its staff see it (GET /garage/{id}/profile). */
export type OwnProfile = {
  garage_id: string;
  slug: string;
  name: string;
  address_line: string;
  city: string;
  district: string | null;
  verification_status: "PENDING" | "VERIFIED" | "SUSPENDED";
  is_demo: boolean;
  description: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  is_accepting_requests: boolean;
  service_radius_km: number;
  services: ServicePrice[];
  working_hours: WorkingHours[];
  /** Uploaded photos; the first is the cover. */
  photos: Photo[];
  my_role: "OWNER" | "STAFF";
  can_edit: boolean;
};

/** Only the fields sent change; null clears a field. */
export type ProfileChanges = Partial<{
  description: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  is_accepting_requests: boolean;
}>;

export type ServiceChoice = { category_code: string; starting_price: string | null };

type Options = { signal?: AbortSignal };
const path = (garageId: string, rest: string) => `/garage/${encodeURIComponent(garageId)}/${rest}`;

export const ownProfileApi = {
  get: (garageId: string, options?: Options) => apiGet<OwnProfile>(path(garageId, "profile"), options),
  update: (garageId: string, changes: ProfileChanges) => apiPatch<OwnProfile>(path(garageId, "profile"), changes),
  setHours: (garageId: string, hours: WorkingHours[]) =>
    apiPut<OwnProfile>(path(garageId, "working-hours"), { working_hours: hours }),
  setServices: (garageId: string, services: ServiceChoice[], radiusKm: number) =>
    apiPut<OwnProfile>(path(garageId, "services"), { services, service_radius_km: radiusKm }),
  addPhoto: (garageId: string, file: File) => apiUpload<Photo>(path(garageId, "photos"), file),
  removePhoto: (garageId: string, photoId: string) =>
    apiDelete<void>(path(garageId, `photos/${encodeURIComponent(photoId)}`)),
};
