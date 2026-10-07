import { describe, expect, it } from "vitest";
import { externalApiBase, PUBLIC_API_BASES } from "./externalUrl";

describe("externalApiBase", () => {
  it("alte App unter der Tailscale-Adresse lädt über die öffentliche Domain", () => {
    expect(externalApiBase("saddlequest-pi.tail1234.ts.net")).toBe("https://saddlequest.de/api");
  });

  it("App unter saddlequest.de weicht auf www aus — sonst bliebe der Link im Webview", () => {
    expect(externalApiBase("saddlequest.de")).toBe("https://www.saddlequest.de/api");
    expect(externalApiBase("SADDLEQUEST.DE")).toBe("https://www.saddlequest.de/api");
  });

  it("App unter www lädt über die Haupt-Domain", () => {
    expect(externalApiBase("www.saddlequest.de")).toBe("https://saddlequest.de/api");
  });

  it("liefert nie den eigenen Host und immer öffentliches HTTPS", () => {
    for (const host of ["saddlequest.de", "www.saddlequest.de", "localhost", ""]) {
      const base = externalApiBase(host);
      expect(new URL(base).hostname).not.toBe(host);
      expect(base.startsWith("https://")).toBe(true);
      expect(PUBLIC_API_BASES).toContain(base);
    }
  });
});
