import React from "react";
import { Composition } from "remotion";
import type { Lang } from "./data";
import { Promo, PROMO_FRAMES } from "./Promo";
import { README_FRAMES, ReadmeDemo } from "./ReadmeDemo";

export const Root: React.FC = () => (
  <>
    <Composition id="Promo" component={Promo} durationInFrames={PROMO_FRAMES} fps={30} width={1080} height={1920} defaultProps={{ lang: "en" as Lang }} />
    <Composition id="ReadmeDemo" component={ReadmeDemo} durationInFrames={README_FRAMES} fps={30} width={1280} height={720} defaultProps={{ lang: "en" as Lang }} />
  </>
);
