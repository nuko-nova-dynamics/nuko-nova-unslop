import {
  createMcpHandler,
  preloadSchemas,
  SUPPORTED_PROTOCOL_VERSIONS,
} from "@modelcontextprotocol/server";

import { ICON_PNG_BASE64 } from "./icon.generated";
import {
  createNukoNovaUnslopServer,
  iconsFor,
  MODERN_PROTOCOL_VERSIONS,
  SERVER_DESCRIPTION,
  SERVER_NAME,
  SERVER_TITLE,
  WEBSITE_URL,
} from "./server";
import { getPrimarySkill } from "./skill-package";

preloadSchemas();

const MCP_ROUTE = "/mcp";
// SEP-2127 reserves <streamable-http-url>/server-card for the Server Card.
const SERVER_CARD_ROUTE = `${MCP_ROUTE}/server-card`;
const AI_CATALOG_ROUTE = "/.well-known/ai-catalog.json";
const PROTOCOL_VERSIONS = [...MODERN_PROTOCOL_VERSIONS, ...SUPPORTED_PROTOCOL_VERSIONS];

/** SEP-2127 Server Card: identity and connection details, fetched before connecting. */
function serverCard(origin: string) {
  return {
    $schema: "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
    name: `io.github.nuko-nova-dynamics/${SERVER_NAME}`,
    version: getPrimarySkill().version,
    title: SERVER_TITLE,
    description: SERVER_DESCRIPTION,
    websiteUrl: WEBSITE_URL,
    repository: { url: WEBSITE_URL, source: "github", subfolder: "apps/mcp" },
    icons: iconsFor(origin),
    remotes: [
      {
        type: "streamable-http",
        url: `${origin}${MCP_ROUTE}`,
        supportedProtocolVersions: PROTOCOL_VERSIONS,
      },
    ],
  };
}

/** AI Catalog that points domain-level discovery at the Server Card. */
function aiCatalog(origin: string) {
  return {
    specVersion: "1.0",
    entries: [
      {
        identifier: `urn:air:${new URL(origin).hostname}:mcp:${SERVER_NAME}`,
        type: "application/mcp-server-card+json",
        url: `${origin}${SERVER_CARD_ROUTE}`,
      },
    ],
  };
}

function discoveryResponse(body: unknown, contentType: string): Response {
  return new Response(JSON.stringify(body), {
    headers: {
      "content-type": contentType,
      "cache-control": "public, max-age=300",
      "access-control-allow-origin": "*",
    },
  });
}

const mcpHandler = createMcpHandler(
  ({ requestInfo }) =>
    createNukoNovaUnslopServer({
      origin: requestInfo ? new URL(requestInfo.url).origin : undefined,
    }),
  {
    legacy: "stateless",
    onerror: (error) => {
      console.error(JSON.stringify({ event: "mcp_error", message: error.message }));
    },
  },
);

// The endpoint is public, unauthenticated, and read-only, so any origin may call it.
const CORS_HEADERS: Record<string, string> = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "POST, GET, DELETE, OPTIONS",
  "access-control-allow-headers": "*",
  "access-control-expose-headers": "mcp-protocol-version, mcp-session-id",
  "access-control-max-age": "86400",
};

function withCors(response: Response): Response {
  const headers = new Headers(response.headers);
  for (const [name, value] of Object.entries(CORS_HEADERS)) {
    headers.set(name, value);
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

function jsonResponse(
  body: Record<string, unknown>,
  init: ResponseInit = {},
): Response {
  const headers = new Headers(init.headers);
  headers.set("content-type", "application/json; charset=utf-8");

  return new Response(JSON.stringify(body), { ...init, headers });
}

let iconBytes: Uint8Array<ArrayBuffer> | undefined;

function iconResponse(): Response {
  iconBytes ??= Uint8Array.from(atob(ICON_PNG_BASE64), (character) => character.charCodeAt(0));
  return new Response(iconBytes, {
    headers: {
      "content-type": "image/png",
      "cache-control": "public, max-age=86400",
      "access-control-allow-origin": "*",
    },
  });
}

const worker = {
  async fetch(
    request: Request,
    _env: unknown,
    _ctx: ExecutionContext,
  ): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === MCP_ROUTE) {
      if (request.method === "OPTIONS") {
        return new Response(null, { status: 204, headers: CORS_HEADERS });
      }
      return withCors(await mcpHandler.fetch(request));
    }

    if (request.method === "GET" && url.pathname === SERVER_CARD_ROUTE) {
      return discoveryResponse(serverCard(url.origin), "application/mcp-server-card+json");
    }

    if (request.method === "GET" && url.pathname === AI_CATALOG_ROUTE) {
      return discoveryResponse(aiCatalog(url.origin), "application/ai-catalog+json");
    }

    if (request.method === "GET" && url.pathname === "/icon.png") {
      return iconResponse();
    }

    if (request.method === "GET" && url.pathname === "/health") {
      const skill = getPrimarySkill();
      return jsonResponse(
        {
          ok: true,
          skillVersion: skill.version,
          sourceSha: skill.commitSha,
          protocolVersions: PROTOCOL_VERSIONS,
        },
        { headers: { "cache-control": "no-store" } },
      );
    }

    if (request.method === "GET" && url.pathname === "/") {
      const skill = getPrimarySkill();
      return jsonResponse(
        {
          name: "Nuko Nova Unslop",
          description:
            "A read-only MCP host for the Nuko Nova Unslop skill package.",
          skillVersion: skill.version,
          sourceSha: skill.commitSha,
          mcp: MCP_ROUTE,
          protocolVersions: PROTOCOL_VERSIONS,
          icon: "/icon.png",
          privacy: "This server accepts no user prose and performs no inference.",
        },
        { headers: { "cache-control": "public, max-age=300" } },
      );
    }

    return jsonResponse({ error: "Not found" }, { status: 404 });
  },
} satisfies ExportedHandler;

export default worker;
