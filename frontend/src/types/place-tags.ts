export type PlaceTag = {
  id: string;
  label: string;
  hint: string;
};

export type PlaceTagGroup = {
  id: string;
  label: string;
  tags: PlaceTag[];
};

export type PlaceTagLimits = {
  max_per_group: number;
  max_total: number;
  min_total: number;
};

export type PlaceTags = {
  version: number;
  limits: PlaceTagLimits;
  groups: PlaceTagGroup[];
  selected: string[];
  onboarding_completed: boolean;
};

export type PlaceTagsPayload = {
  version: number;
  tags: string[];
};
