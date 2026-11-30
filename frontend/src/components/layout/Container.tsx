import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

/** Centered 1200 px column with the shared gutters: 16 px on mobile, 24 px on tablet, 48 px on desktop. */
export function Container({ className, ...props }: ComponentProps<"div">) {
  return (
    <div className={cn("max-w-site mx-auto w-full px-4 sm:px-6 lg:px-12", className)} {...props} />
  );
}
