import { Hero } from "@/features/home/Hero";
import { HowItWorks } from "@/features/home/HowItWorks";
import { Personalization, PhotoBand } from "@/features/home/Personalization";
import { StartPaths } from "@/features/home/StartPaths";

export default function HomePage() {
  return (
    <>
      <Hero />
      <HowItWorks />
      <Personalization />
      <PhotoBand />
      <StartPaths />
    </>
  );
}
