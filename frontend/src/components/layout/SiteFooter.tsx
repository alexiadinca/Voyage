import { LogoMark } from "@/components/brand/Logo";

import { Container } from "./Container";

export function SiteFooter() {
  return (
    <footer className="bg-lagoon text-ivory">
      <Container className="flex flex-col gap-3 py-6 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-center gap-2 font-semibold tracking-tight">
          <LogoMark className="size-6" />
          Voyage
        </p>
        <p className="text-ivory/80 text-sm">Personalized trips, planned day by day.</p>
      </Container>
    </footer>
  );
}
