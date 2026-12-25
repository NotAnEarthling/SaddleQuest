// Grafikstufe (lib/gfx3d.ts) als React-State — folgt Wechseln aus anderen Komponenten.
import { useEffect, useState } from "react";
import { gfxLevel, onGfxChange, setGfxLevel, type GfxLevel } from "../lib/gfx3d";

export function useGfxLevel(): [GfxLevel, (level: GfxLevel) => void] {
  const [level, setLevel] = useState<GfxLevel>(gfxLevel);
  useEffect(() => onGfxChange(setLevel), []);
  return [level, setGfxLevel];
}
