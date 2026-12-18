/** "Toyota Corolla 2015" from the optional car fields of a post. */
export function carLabel(post: { car_make: string | null; car_model: string | null; car_year: number | null }): string {
  return [post.car_make, post.car_model, post.car_year].filter(Boolean).join(" ");
}
