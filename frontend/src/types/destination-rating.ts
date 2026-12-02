export type DestinationAnswer = "visited" | "want_to_go" | "not_for_me" | "no_opinion";
export type TravelSeason = "spring" | "summer" | "autumn" | "winter";

/** Body of `PUT /api/v1/profile/destination-ratings/{destination_id}`. */
export type DestinationRatingUpdate = {
  answer: DestinationAnswer;
  stars: number | null;
  season: TravelSeason | null;
};

export type DestinationRating = DestinationRatingUpdate & {
  destination_id: string;
  top_rank: number | null;
};

/** Everything the traveler has saved. Returned by every destination rating endpoint. */
export type DestinationRatings = {
  ratings: DestinationRating[];
  top_destination_ids: string[];
};
