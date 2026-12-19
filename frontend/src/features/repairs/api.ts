/**
 * Repair requests, offers, bookings and disputes: API calls and types.
 * Mirrors the backend schemas (repair_requests and bookings modules).
 * Money is a decimal string; totals always come from the server.
 */

import type { Money, Page, Rating, ServiceCategory } from "@/features/garages/api";
import { apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "@/shared/api/client";

type Options = { signal?: AbortSignal };

// --- Vehicles ---------------------------------------------------------------------

export type FuelType = "PETROL" | "DIESEL" | "HYBRID" | "ELECTRIC" | "LPG" | "OTHER";
export type Transmission = "MANUAL" | "AUTOMATIC" | "OTHER";

export type Vehicle = {
  id: string;
  make: string;
  model: string;
  year: number;
  fuel_type: FuelType | null;
  transmission: Transmission | null;
  plate_number: string | null;
  vin: string | null;
  created_at: string;
  updated_at: string;
};

export type VehicleInput = {
  make: string;
  model: string;
  year: number;
  fuel_type?: FuelType | null;
  transmission?: Transmission | null;
  plate_number?: string | null;
  vin?: string | null;
};

/** For PATCH: only the fields sent change; null clears an optional field. */
export type VehicleChanges = Partial<VehicleInput>;

// --- Requests and offers -------------------------------------------------------------

export type RequestStatus = "OPEN" | "BOOKED" | "CANCELLED" | "CLOSED";
export type QuotationStatus = "SUBMITTED" | "WITHDRAWN" | "ACCEPTED" | "NOT_SELECTED";
export type ItemKind = "LABOR" | "PART" | "DIAGNOSTIC";
export type PriceType = "ESTIMATE" | "CONFIRMED";
export type QuoteSort = "price" | "duration" | "distance" | "rating";

export type VehicleBrief = {
  id: string;
  make: string;
  model: string;
  year: number;
  plate_number: string | null;
};

export type GarageBrief = {
  id: string;
  slug: string;
  name: string;
  city: string;
  district: string | null;
  address_line: string;
  phone: string | null;
  email: string | null;
  latitude: number;
  longitude: number;
  rating: Rating;
  verification_status: "PENDING" | "VERIFIED" | "SUSPENDED";
};

export type EligibleGarage = { garage: GarageBrief; distance_km: number };

export type QuotationItem = {
  kind: ItemKind;
  description: string;
  quantity: string;
  unit_price: Money;
  line_total: Money;
};

export type Quotation = {
  id: string;
  repair_request_id: string;
  garage: GarageBrief | null;
  status: QuotationStatus;
  price_type: PriceType;
  items: QuotationItem[];
  labor_total: Money;
  parts_total: Money;
  diagnostic_total: Money;
  total: Money;
  estimated_duration_hours: number;
  notes: string | null;
  appointment_options: string[];
  created_at: string;
  decided_at: string | null;
  distance_km: number | null;
  /** Only on the garage's own offer list. */
  request_title?: string | null;
};

export type RepairRequest = {
  id: string;
  status: RequestStatus;
  title: string;
  symptoms: string;
  category: ServiceCategory | null;
  vehicle: VehicleBrief | null;
  latitude: number;
  longitude: number;
  district: string;
  address_details: string | null;
  recipients: GarageBrief[];
  live_quote_count: number;
  created_at: string;
  updated_at: string;
  cancelled_at: string | null;
  photos: Photo[];
};

/** A stored photo. `url` checks access and redirects to a short-lived link. */
export type Photo = {
  id: string;
  content_type: string;
  size_bytes: number;
  width: number;
  height: number;
  created_at: string;
  url: string;
};

export type RepairRequestChanges = Partial<Pick<RepairRequest, "title" | "symptoms" | "address_details">>;

export type RepairRequestInput = {
  vehicle_id: string;
  service_category_id: string;
  title: string;
  symptoms: string;
  latitude: number;
  longitude: number;
  district: string;
  address_details: string | null;
  garage_ids: string[];
};

export type GarageRepairRequest = {
  id: string;
  status: RequestStatus;
  title: string;
  symptoms: string;
  category: ServiceCategory | null;
  vehicle: VehicleBrief | null;
  customer_name: string;
  approximate_latitude: number;
  approximate_longitude: number;
  district: string;
  distance_km: number | null;
  created_at: string;
  my_quotation: Quotation | null;
  /** Shown while the request is open, and to the booked garage. */
  photos: Photo[];
};

export type QuotationItemInput = {
  kind: ItemKind;
  description: string;
  quantity: string;
  unit_price: string;
};

export type QuotationInput = {
  price_type: PriceType;
  items: QuotationItemInput[];
  estimated_duration_hours: number;
  notes: string | null;
  appointment_options: string[];
};

// --- Bookings ----------------------------------------------------------------------------

export type BookingStatus =
  | "CONFIRMED"
  | "IN_REPAIR"
  | "AWAITING_CONFIRMATION"
  | "DISPUTED"
  | "COMPLETED";
export type ProposalStatus = "PENDING" | "APPROVED" | "REJECTED" | "WITHDRAWN";
export type DisputeResolution = "COMPLETED" | "BACK_TO_REPAIR";

export type BookingEvent = {
  from_status: BookingStatus | null;
  to_status: BookingStatus;
  actor_role: "GARAGE" | "CUSTOMER" | "ADMIN" | "SYSTEM";
  note: string | null;
  created_at: string;
};

export type ProgressUpdate = { id: string; message: string; author_name: string; created_at: string; photos: Photo[] };

export type Proposal = {
  id: string;
  status: ProposalStatus;
  reason: string;
  items: { kind: "LABOR" | "PART"; description: string; quantity: string; unit_price: Money; line_total: Money }[];
  labor_total: Money;
  parts_total: Money;
  total: Money;
  created_at: string;
  decided_at: string | null;
  decision_note: string | null;
  photos: Photo[];
};

export type Dispute = {
  id: string;
  booking_id: string;
  status: "OPEN" | "RESOLVED";
  reason: string;
  resolution: DisputeResolution | null;
  resolution_note: string | null;
  created_at: string;
  resolved_at: string | null;
};

export type BookingReview = {
  id: string;
  rating: number;
  comment: string | null;
  author_name: string;
  created_at: string;
  /** Hidden by an admin: not public and not counted in the rating. */
  hidden: boolean;
};

export type Booking = {
  id: string;
  status: BookingStatus;
  scheduled_for: string | null;
  created_at: string;
  done_marked_at: string | null;
  auto_confirm_at: string | null;
  completed_at: string | null;
  completion_source: "CUSTOMER" | "AUTO" | "ADMIN" | null;
  request: {
    id: string;
    title: string;
    symptoms: string;
    category: ServiceCategory | null;
    vehicle: VehicleBrief | null;
    district: string;
    latitude: number;
    longitude: number;
    address_details: string | null;
  };
  quotation: Quotation;
  garage: GarageBrief | null;
  customer_name: string;
  agreed_price: { quotation_total: Money; approved_extra: Money; total: Money };
  has_pending_proposal: boolean;
  events: BookingEvent[];
  progress: ProgressUpdate[];
  proposals: Proposal[];
  dispute: Dispute | null;
  review: BookingReview | null;
};

export type ProposalInput = {
  reason: string;
  items: { kind: "LABOR" | "PART"; description: string; quantity: string; unit_price: string }[];
};

export type AdminDispute = { dispute: Dispute; booking: Booking };

// --- Calls ------------------------------------------------------------------------------------

const enc = encodeURIComponent;

export const vehiclesApi = {
  list: (options?: Options) => apiGet<Page<Vehicle>>("/vehicles?limit=100", options),
  add: (input: VehicleInput) => apiPost<Vehicle>("/vehicles", input),
  update: (id: string, changes: VehicleChanges) => apiPatch<Vehicle>(`/vehicles/${enc(id)}`, changes),
  remove: (id: string) => apiDelete<void>(`/vehicles/${enc(id)}`),
};

export const requestsApi = {
  eligibleGarages: (categoryId: string, lat: number, lon: number, options?: Options) =>
    apiGet<EligibleGarage[]>(
      `/repair-requests/eligible-garages?${new URLSearchParams({
        category_id: categoryId,
        lat: lat.toFixed(6),
        lon: lon.toFixed(6),
      })}`,
      options,
    ),
  create: (input: RepairRequestInput) => apiPost<RepairRequest>("/repair-requests", input),
  list: (offset: number, options?: Options) =>
    apiGet<Page<RepairRequest>>(`/repair-requests?limit=20&offset=${offset}`, options),
  get: (id: string, options?: Options) => apiGet<RepairRequest>(`/repair-requests/${enc(id)}`, options),
  update: (id: string, changes: RepairRequestChanges) =>
    apiPatch<RepairRequest>(`/repair-requests/${enc(id)}`, changes),
  cancel: (id: string) => apiPost<RepairRequest>(`/repair-requests/${enc(id)}/cancel`),
  addPhoto: (id: string, file: File) => apiUpload<Photo>(`/repair-requests/${enc(id)}/photos`, file),
  removePhoto: (id: string, photoId: string) =>
    apiDelete<void>(`/repair-requests/${enc(id)}/photos/${enc(photoId)}`),
  quotations: (id: string, sort: QuoteSort, options?: Options) =>
    apiGet<Quotation[]>(`/repair-requests/${enc(id)}/quotations?sort=${sort}`, options),
  accept: (requestId: string, quotationId: string, appointment: string | null) =>
    apiPost<Booking>(`/repair-requests/${enc(requestId)}/quotations/${enc(quotationId)}/accept`, {
      appointment,
    }),
};

export const bookingsApi = {
  list: (offset: number, options?: Options) =>
    apiGet<Page<Booking>>(`/bookings?limit=20&offset=${offset}`, options),
  forRequest: async (requestId: string, options?: Options) => {
    const page = await apiGet<Page<Booking>>(
      `/bookings?repair_request_id=${enc(requestId)}&limit=1`,
      options,
    );
    return page.items[0] ?? null;
  },
  get: (id: string, options?: Options) => apiGet<Booking>(`/bookings/${enc(id)}`, options),
  confirm: (id: string) => apiPost<Booking>(`/bookings/${enc(id)}/confirm-completion`),
  dispute: (id: string, reason: string) => apiPost<Booking>(`/bookings/${enc(id)}/dispute`, { reason }),
  review: (id: string, rating: number, comment: string | null) =>
    apiPost<Booking>(`/bookings/${enc(id)}/review`, { rating, comment }),
  decide: (id: string, proposalId: string, approve: boolean, note: string | null) =>
    apiPost<Booking>(
      `/bookings/${enc(id)}/additional-work/${enc(proposalId)}/${approve ? "approve" : "reject"}`,
      { note },
    ),
};

export const garageWorkApi = {
  feed: (garageId: string, offset: number, status: RequestStatus | null, options?: Options) =>
    apiGet<Page<GarageRepairRequest>>(
      `/garage/${enc(garageId)}/repair-requests?limit=20&offset=${offset}${status ? `&status=${status}` : ""}`,
      options,
    ),
  request: (garageId: string, requestId: string, options?: Options) =>
    apiGet<GarageRepairRequest>(`/garage/${enc(garageId)}/repair-requests/${enc(requestId)}`, options),
  quote: (garageId: string, requestId: string, input: QuotationInput) =>
    apiPost<Quotation>(`/garage/${enc(garageId)}/repair-requests/${enc(requestId)}/quotations`, input),
  withdraw: (garageId: string, quotationId: string) =>
    apiPost<Quotation>(`/garage/${enc(garageId)}/quotations/${enc(quotationId)}/withdraw`),
  quotations: (garageId: string, offset: number, options?: Options) =>
    apiGet<Page<Quotation>>(`/garage/${enc(garageId)}/quotations?limit=20&offset=${offset}`, options),
  bookings: (garageId: string, offset: number, options?: Options) =>
    apiGet<Page<Booking>>(`/garage/${enc(garageId)}/bookings?limit=20&offset=${offset}`, options),
  booking: (garageId: string, bookingId: string, options?: Options) =>
    apiGet<Booking>(`/garage/${enc(garageId)}/bookings/${enc(bookingId)}`, options),
  setStatus: (garageId: string, bookingId: string, status: "IN_REPAIR" | "AWAITING_CONFIRMATION") =>
    apiPost<Booking>(`/garage/${enc(garageId)}/bookings/${enc(bookingId)}/status`, { status }),
  progress: (garageId: string, bookingId: string, message: string) =>
    apiPost<Booking>(`/garage/${enc(garageId)}/bookings/${enc(bookingId)}/progress`, { message }),
  propose: (garageId: string, bookingId: string, input: ProposalInput) =>
    apiPost<Booking>(`/garage/${enc(garageId)}/bookings/${enc(bookingId)}/additional-work`, input),
  withdrawProposal: (garageId: string, bookingId: string, proposalId: string) =>
    apiPost<Booking>(
      `/garage/${enc(garageId)}/bookings/${enc(bookingId)}/additional-work/${enc(proposalId)}/withdraw`,
    ),
  /** Photos on a progress update ("progress") or an extra-work proposal ("additional-work"). */
  addPhoto: (garageId: string, bookingId: string, owner: BookingPhotoOwner, ownerId: string, file: File) =>
    apiUpload<Photo>(`/garage/${enc(garageId)}/bookings/${enc(bookingId)}/${owner}/${enc(ownerId)}/photos`, file),
  removePhoto: (garageId: string, bookingId: string, owner: BookingPhotoOwner, ownerId: string, photoId: string) =>
    apiDelete<void>(
      `/garage/${enc(garageId)}/bookings/${enc(bookingId)}/${owner}/${enc(ownerId)}/photos/${enc(photoId)}`,
    ),
};

export type BookingPhotoOwner = "progress" | "additional-work";

export const adminApi = {
  disputes: (status: "OPEN" | "RESOLVED", offset: number, options?: Options) =>
    apiGet<Page<AdminDispute>>(`/admin/disputes?status=${status}&limit=20&offset=${offset}`, options),
  resolve: (disputeId: string, resolution: DisputeResolution, note: string) =>
    apiPost<AdminDispute>(`/admin/disputes/${enc(disputeId)}/resolve`, { resolution, note }),
};

/** The most garages one request can go to (server setting; the server has the final say). */
export const MAX_RECIPIENTS = 5;
