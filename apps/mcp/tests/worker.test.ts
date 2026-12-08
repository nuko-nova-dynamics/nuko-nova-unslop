import { readFile } from "node:fs/promises";
import path from "node:path";

import { describe, expect, it } from "vitest";

import worker from "../src/index";
import { MODERN_PROTOCOL_VERSIONS } from "../src/server";

const ORIGIN = "https://unslop.example.test";

const executionContext = {
  passThroughOnException() {},
  waitUntil() {},
} as unknown as ExecutionContext;

function fetchWorker(pathname: string, init?: RequestInit): Promise<Response> {
  return worker.fetch(new Request(`${ORIGIN}${pathname}`, init), {}, executionContext);
}

/** One 2026-07-28 request: no handshake, version and client identity on every call. */
function modernRequest(method: string, params: Record<string, unknown> = {}, headers: Record<string, string> = {}) {
  return fetchWorker("/mcp", {
    method: "POST",
    headers: {
      accept: "application/json, text/event-stream",
      "content-type": "application/json",
      "mcp-protocol-version": "2026-07-28",
      "mcp-method": method,
      ...headers,
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method,
      params: {
        ...params,
        _meta: {
          "io.modelcontextprotocol/protocolVersion": "2026-07-28",
          "io.modelcontextprotocol/clientCapabilities": {},
          "io.modelcontextprotocol/clientInfo": { name: "worker-test", version: "1.0.0" },
        },
      },
    }),
  });
}

describe("Cloudflare Worker edge", () => {
  it("describes the public read-only endpoint", async () => {
    const response = await fetchWorker("/");

    expect(response.status).toBe(200);
    expect(response.headers.get("cache-control")).toContain("public");
    await expect(response.json()).resolves.toMatchObject({
      name: "Nuko Nova Unslop",
      mcp: "/mcp",
      icon: "/icon.png",
      protocolVersions: expect.arrayContaining(["2026-07-28", "2025-11-25"]),
      privacy: "This server accepts no user prose and performs no inference.",
    });
  });

  it("provides a health check and rejects unknown routes", async () => {
    const health = await fetchWorker("/health");
    const missing = await fetchWorker("/unknown");

    expect(health.status).toBe(200);
    await expect(health.json()).resolves.toMatchObject({ ok: true });
    expect(missing.status).toBe(404);
  });

  it("serves the marketplace icon", async () => {
    const response = await fetchWorker("/icon.png");
    const expected = await readFile(path.resolve(import.meta.dirname, "../../../assets/icon.png"));

    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("image/png");
    expect(Buffer.from(await response.arrayBuffer()).equals(expected)).toBe(true);
  });

  it("publishes an SEP-2127 Server Card and an AI Catalog that points to it", async () => {
    const catalogResponse = await fetchWorker("/.well-known/ai-catalog.json");
    expect(catalogResponse.status).toBe(200);
    expect(catalogResponse.headers.get("content-type")).toBe("application/ai-catalog+json");
    const catalog = (await catalogResponse.json()) as { entries: { url: string; type: string }[] };
    expect(catalog).toMatchObject({
      specVersion: "1.0",
      entries: [
        {
          identifier: "urn:air:unslop.example.test:mcp:nuko-nova-unslop",
          type: "application/mcp-server-card+json",
          url: `${ORIGIN}/mcp/server-card`,
        },
      ],
    });

    const cardResponse = await fetchWorker("/mcp/server-card", {
      headers: { accept: "application/mcp-server-card+json" },
    });
    expect(cardResponse.status).toBe(200);
    expect(cardResponse.headers.get("content-type")).toBe("application/mcp-server-card+json");
    expect(cardResponse.headers.get("access-control-allow-origin")).toBe("*");
    const card = (await cardResponse.json()) as Record<string, unknown>;
    expect(card).toMatchObject({
      $schema: "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
      name: "io.github.nuko-nova-dynamics/nuko-nova-unslop",
      title: "Unslop",
      icons: [{ src: `${ORIGIN}/icon.png` }],
      remotes: [
        {
          type: "streamable-http",
          url: `${ORIGIN}/mcp`,
          supportedProtocolVersions: expect.arrayContaining(["2026-07-28", "2025-11-25"]),
        },
      ],
    });

    // The card must not contradict what server/discover reports once connected.
    const { result } = (await (await modernRequest("server/discover")).json()) as {
      result: { _meta: Record<string, { version: string; description: string; title: string }> };
    };
    const serverInfo = result._meta["io.modelcontextprotocol/serverInfo"]!;
    expect(card).toMatchObject({
      version: serverInfo.version,
      description: serverInfo.description,
      title: serverInfo.title,
    });
  });

  it("answers CORS preflight and adds CORS headers to MCP responses", async () => {
    const preflight = await fetchWorker("/mcp", {
      method: "OPTIONS",
      headers: { origin: "https://inspector.example.test", "access-control-request-method": "POST" },
    });
    expect(preflight.status).toBe(204);
    expect(preflight.headers.get("access-control-allow-origin")).toBe("*");
    expect(preflight.headers.get("access-control-allow-methods")).toContain("POST");

    const response = await modernRequest("server/discover");
    expect(response.headers.get("access-control-allow-origin")).toBe("*");
    expect(response.headers.get("access-control-expose-headers")).toContain("mcp-protocol-version");
  });

  it("handles 2025-11-25 initialization at the single public route", async () => {
    const response = await fetchWorker("/mcp", {
      method: "POST",
      headers: {
        accept: "application/json, text/event-stream",
        "content-type": "application/json",
      },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: {
          protocolVersion: "2025-11-25",
          capabilities: {},
          clientInfo: { name: "worker-test", version: "1.0.0" },
        },
      }),
    });

    expect(response.status).toBe(200);
    const body = await response.text();
    expect(body).toContain("nuko-nova-unslop");
    expect(body).toContain("io.modelcontextprotocol/skills");
  });

  it("advertises 2026-07-28 through server/discover with a public cache hint", async () => {
    const response = await modernRequest("server/discover");

    expect(response.status).toBe(200);
    const { result } = (await response.json()) as { result: Record<string, unknown> };
    expect(result).toMatchObject({
      supportedVersions: [...MODERN_PROTOCOL_VERSIONS],
      capabilities: {
        extensions: { "io.modelcontextprotocol/skills": { directoryRead: true } },
        prompts: {},
        completions: {},
      },
      _meta: {
        "io.modelcontextprotocol/serverInfo": {
          name: "nuko-nova-unslop",
          icons: [{ src: `${ORIGIN}/icon.png` }],
        },
      },
      ttlMs: 3_600_000,
      cacheScope: "public",
    });
  });

  it("marks 2026-07-28 list and read results cacheable and identifies the server", async () => {
    const uri = "skill://nuko-nova-unslop/nuko-nova-unslop/SKILL.md";
    for (const response of [
      await modernRequest("tools/list"),
      await modernRequest("prompts/list"),
      await modernRequest("resources/read", { uri }, { "mcp-name": uri }),
    ]) {
      expect(response.status).toBe(200);
      const { result } = (await response.json()) as { result: Record<string, unknown> };
      expect(result).toMatchObject({
        resultType: "complete",
        ttlMs: 3_600_000,
        cacheScope: "public",
        _meta: { "io.modelcontextprotocol/serverInfo": { name: "nuko-nova-unslop" } },
      });
    }
  });
});
