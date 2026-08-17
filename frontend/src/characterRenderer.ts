import type { CharacterConfig } from "./types";

// Stable renderer boundary for Character Creator 2D v2.
// CharacterConfig stays at 17 frozen IDs; renderer/cache keys are derived only.
export interface CharacterRenderPlan {
  bustKey: "bust.default";
  headKey: string;
  faceClipKey: string;
  hairBackKey: string;
  hairShadowKey: string;
  hairFrontKey: string;
  hairOcclusionKey: string;
  eyesScleraKey: string;
  eyesIrisKey: string;
  eyesInkKey: string;
  irisClipKey: string;
  eyebrowsKey: string;
  noseKey: string;
  facialHairKey: string | null;
  mouthKey: string;
  skinPaletteKey: string;
  hairPaletteKey: string;
  irisPaletteKey: string;
}

export function buildCharacterRenderPlan(config: CharacterConfig): CharacterRenderPlan {
  return {
    bustKey: "bust.default",
    headKey: `head.${config.base_face}.${config.chin_shape}`,
    faceClipKey: `faceclip.${config.base_face}.${config.chin_shape}`,
    hairBackKey: `hair.${config.hairstyle}.back`,
    hairShadowKey: `hair.${config.hairstyle}.shadow`,
    hairFrontKey: `hair.${config.hairstyle}.front`,
    hairOcclusionKey: `hair.${config.hairstyle}.occlusion`,
    eyesScleraKey: `eyes.${config.eye_shape}.sclera`,
    eyesIrisKey: `eyes.${config.eye_shape}.iris`,
    eyesInkKey: `eyes.${config.eye_shape}.ink`,
    irisClipKey: `eyes.${config.eye_shape}.irisclip`,
    eyebrowsKey: `surface.eyebrows.${config.eyebrow_shape}.${config.eyebrow_thickness}`,
    noseKey: `surface.nose.${config.nose_shape}.${config.nose_size}`,
    facialHairKey:
      config.facial_hair === "FH01"
        ? null
        : `surface.facialhair.${config.facial_hair}.${config.base_face}.${config.chin_shape}`,
    mouthKey: `surface.mouth.${config.mouth_shape}.${config.mouth_width}.${config.lip_height}.${config.lip_projection}.${config.lip_ratio}`,
    skinPaletteKey: `palette.skin.${config.skin_tone}`,
    hairPaletteKey: `palette.hair.${config.hair_color}`,
    irisPaletteKey: `palette.iris.${config.eye_color}`,
  };
}

export function characterRenderCacheKey(config: CharacterConfig): string {
  return [
    config.base_face,
    config.skin_tone,
    config.hairstyle,
    config.hair_color,
    config.facial_hair,
    config.eye_shape,
    config.eye_color,
    config.eyebrow_shape,
    config.eyebrow_thickness,
    config.nose_shape,
    config.nose_size,
    config.mouth_shape,
    config.mouth_width,
    config.lip_height,
    config.lip_projection,
    config.lip_ratio,
    config.chin_shape,
  ].join("|");
}
