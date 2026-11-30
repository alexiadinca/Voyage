import Link from "next/link";
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "outline";
export type ButtonSize = "md" | "lg";
/** The surface the control sits on. Sets the focus ring color so it stays visible. */
export type ButtonSurface = "light" | "dark";

type StyleOptions = {
  variant?: ButtonVariant;
  size?: ButtonSize;
  surface?: ButtonSurface;
  fullWidth?: boolean;
  className?: string;
};

const base =
  "inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-control font-semibold " +
  "transition-[background-color,border-color,color,transform] duration-150 ease-out " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 active:translate-y-px " +
  "disabled:pointer-events-none disabled:opacity-60 motion-reduce:transition-none motion-reduce:active:translate-y-0";

const sizes: Record<ButtonSize, string> = {
  md: "min-h-11 px-4 text-[0.9375rem]",
  lg: "min-h-12 px-6 text-base",
};

const variants: Record<ButtonVariant, string> = {
  /** Lagoon with ivory text. Main action on light surfaces. */
  primary: "bg-lagoon text-ivory hover:bg-lagoon/90 active:bg-lagoon/80",
  /** Sky blue with ink text. */
  secondary: "bg-sky text-ink hover:bg-sky/85 active:bg-sky/75",
  /** Text-only control for lagoon surfaces. */
  ghost: "text-ivory hover:bg-ivory/10 active:bg-ivory/15",
  /** Outlined control for lagoon surfaces. */
  outline:
    "border border-ivory/40 text-ivory hover:border-ivory/70 hover:bg-ivory/10 active:bg-ivory/15",
};

const focusRing: Record<ButtonSurface, string> = {
  light: "focus-visible:outline-ink",
  dark: "focus-visible:outline-ivory",
};

export function buttonStyles({
  variant = "primary",
  size = "md",
  surface = "light",
  fullWidth = false,
  className,
}: StyleOptions = {}): string {
  return cn(
    base,
    sizes[size],
    variants[variant],
    focusRing[surface],
    fullWidth && "w-full",
    className,
  );
}

type ButtonProps = ComponentProps<"button"> & Omit<StyleOptions, "className">;

export function Button({
  variant,
  size,
  surface,
  fullWidth,
  className,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={buttonStyles({ variant, size, surface, fullWidth, className })}
      {...props}
    />
  );
}

type ButtonLinkProps = ComponentProps<typeof Link> & Omit<StyleOptions, "className">;

export function ButtonLink({
  variant,
  size,
  surface,
  fullWidth,
  className,
  ...props
}: ButtonLinkProps) {
  return (
    <Link className={buttonStyles({ variant, size, surface, fullWidth, className })} {...props} />
  );
}
