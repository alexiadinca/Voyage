/** Body of `PUT /api/v1/profile/destination-picks`: three lists of five destination ids. */
export type DestinationPicksPayload = {
  /** Favorites, favorite first. */
  top: string[];
  /** Five more the traveler would enjoy, in no order. */
  liked: string[];
  /** The five that appeal to the traveler least, in no order. */
  least: string[];
};

/**
 * Returned by `GET` and `PUT /api/v1/profile/destination-picks`. Before the first save,
 * `completed` is false and only `top` can be filled, from the old rating page.
 */
export type DestinationPicks = DestinationPicksPayload & { completed: boolean };
