import type { VehicleChanges, VehicleInput } from "./api";

/** Only what changed, so an edit never overwrites fields the user did not touch. */
export function changedFields(before: VehicleInput, after: VehicleInput): VehicleChanges {
  const changes: VehicleChanges = {};
  for (const key of Object.keys(after) as (keyof VehicleInput)[]) {
    if (after[key] !== before[key]) Object.assign(changes, { [key]: after[key] });
  }
  return changes;
}
