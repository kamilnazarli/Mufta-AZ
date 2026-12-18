/**
 * Quick checks before uploading, for fast feedback only: the server checks
 * every photo again from its content (DESIGN.md §9).
 */
import { N_ } from "@/i18n";

import { requestsApi } from "./api";
import { describeRepairError } from "./errors";

export const MAX_PHOTOS = 10;
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const PHOTO_ACCEPT = PHOTO_TYPES.join(",");

/** An untranslated message key when the file will be refused, else null. */
export function photoProblem(file: File): string | null {
  if (!(PHOTO_TYPES as readonly string[]).includes(file.type)) {
    return N_("This file is not a JPEG, PNG or WebP photo.");
  }
  if (file.size > MAX_PHOTO_BYTES) return N_("This photo is too large. Each photo can be at most 10 MB.");
  return null;
}

/**
 * Uploads photos one by one. Resolves with how many failed; the first
 * failure's message is shown and the rest are not tried.
 */
export async function uploadPhotos(requestId: string, files: File[], onError: (message: string) => void): Promise<number> {
  for (const [index, file] of files.entries()) {
    try {
      await requestsApi.addPhoto(requestId, file);
    } catch (err) {
      onError(describeRepairError(err));
      return files.length - index;
    }
  }
  return 0;
}
