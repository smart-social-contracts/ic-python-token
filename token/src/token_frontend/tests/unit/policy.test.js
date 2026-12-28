import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { resolveConfig } from "../../src/lib/config.js";

it("lets the page call the address it calls on the Internet Computer", () => {
  const assets = readFileSync("static/.ic-assets.json5", "utf8");
  const connect = /connect-src ([^;]+);/.exec(assets)[1].split(" ");
  const { agentOptions } = resolveConfig({ location: new URL("https://test-money.example/") });
  expect(connect).toContain(agentOptions.host);
  expect(assets).toContain("frame-ancestors 'none'");
});
