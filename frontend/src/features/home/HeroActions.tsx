import { EntryButton } from "./EntryButton";

/** The two labelled homepage entry points. Side by side when there is room, stacked otherwise. */
export function HeroActions() {
  return (
    <div className="grid gap-5 sm:grid-cols-2 sm:gap-4 lg:grid-cols-1 xl:grid-cols-2">
      <div className="flex flex-col gap-2.5">
        <p id="entry-discover" className="text-ink/75 text-sm font-semibold">
          Still deciding?
        </p>
        <EntryButton flow="discover" fullWidth describedBy="entry-discover" />
      </div>
      <div className="flex flex-col gap-2.5">
        <p id="entry-plan" className="text-ink/75 text-sm font-semibold">
          Have a place in mind?
        </p>
        <EntryButton flow="plan" fullWidth describedBy="entry-plan" />
      </div>
    </div>
  );
}
