import { Hero } from "@/features/home/Hero";
import { HowItWorks } from "@/features/home/HowItWorks";
import { Personalization } from "@/features/home/Personalization";
import { StartPaths } from "@/features/home/StartPaths";

export default function HomePage() {
  return (
    <>
      <Hero />
      <Personalization />
      <HowItWorks />
      <StartPaths />
    </>
  );
}
