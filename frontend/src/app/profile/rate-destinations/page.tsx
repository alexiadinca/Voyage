import { redirect } from "next/navigation";

import { EDIT_DESTINATION_PICKS_HREF } from "@/lib/profile/destination-picks";

/** The old rating page (VOY-135) was replaced by the destination picks (VOY-145). */
export default function RateDestinationsPage() {
  redirect(EDIT_DESTINATION_PICKS_HREF);
}
