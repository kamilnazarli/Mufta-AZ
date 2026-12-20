export const BELL_REFRESH_EVENT = "mufta:refresh-bell";

/** Asks the header bell to fetch its count now, after something was read. */
export function refreshBell(): void {
  window.dispatchEvent(new Event(BELL_REFRESH_EVENT));
}
