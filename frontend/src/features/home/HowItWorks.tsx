import { Container } from "@/components/layout/Container";

const steps = [
  {
    title: "Share how you like to travel",
    body: "Nine quick questions about your interests, pace, comfort and climate build a travel profile. Every recommendation starts from it.",
    icon: PreferencesIcon,
  },
  {
    title: "Explore places picked for you",
    body: "Machine learning ranks destinations and places by how well they match your profile, then pins them on an interactive map so you can see what sits close together.",
    icon: MapIcon,
  },
  {
    title: "Shape your trip day by day",
    body: "Your chosen places become an editable daily itinerary. Reorder stops yourself, or ask the AI assistant to adjust a day.",
    icon: CalendarIcon,
  },
];

export function HowItWorks() {
  return (
    <section aria-labelledby="how-it-works-title" className="border-ink/10 border-t">
      <Container className="py-16 lg:py-24">
        <h2
          id="how-it-works-title"
          className="text-ink text-[1.75rem] font-semibold tracking-tight lg:text-[2rem]"
        >
          How Voyage works
        </h2>
        <ol className="mt-10 grid gap-10 md:grid-cols-3 md:gap-8 lg:gap-12">
          {steps.map(({ title, body, icon: Icon }, index) => (
            <li key={title} className="flex flex-col">
              <span className="bg-sky text-lagoon flex size-12 items-center justify-center rounded-full">
                <Icon />
              </span>
              <p className="text-lagoon mt-5 text-sm font-semibold">Step {index + 1}</p>
              <h3 className="text-ink mt-1 text-xl font-semibold tracking-tight">{title}</h3>
              <p className="text-ink/80 mt-2 max-w-prose">{body}</p>
            </li>
          ))}
        </ol>
      </Container>
    </section>
  );
}

function IconFrame({ children }: { children: React.ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      className="size-6"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

function PreferencesIcon() {
  return (
    <IconFrame>
      <path d="M4 7h9M17 7h3M4 17h3M11 17h9" />
      <circle cx="15" cy="7" r="2" />
      <circle cx="9" cy="17" r="2" />
    </IconFrame>
  );
}

function MapIcon() {
  return (
    <IconFrame>
      <path d="M12 21s-6-5.3-6-10.5a6 6 0 1 1 12 0C18 15.7 12 21 12 21z" />
      <circle cx="12" cy="10.5" r="2.2" />
    </IconFrame>
  );
}

function CalendarIcon() {
  return (
    <IconFrame>
      <rect x="4" y="5.5" width="16" height="14.5" rx="2.5" />
      <path d="M8 3.5v4M16 3.5v4M4 10h16M8.5 14h3M8.5 17h6" />
    </IconFrame>
  );
}
