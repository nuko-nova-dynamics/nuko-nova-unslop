import {
  completable,
  INVALID_PARAMS,
  McpServer,
  ProtocolError,
  type CacheHint,
  type Icon,
} from "@modelcontextprotocol/server";
import {
  memorySkillFiles,
  SkillsExtension,
  type SkillCatalog,
} from "@modelcontextprotocol/server/ext/skills";
import { z } from "zod";

import {
  findPrimarySkill,
  listServedSkills,
  SKILL_URI_PREFIX,
  skillFileRecord,
  type ServedSkill,
} from "./skill-package";

export const SERVER_NAME = "nuko-nova-unslop";
export const SERVER_TITLE = "Unslop";
export const SERVER_DESCRIPTION =
  "Read-only host for the Nuko Nova Unslop writing skills. It serves skill files and accepts no user prose.";
export const WEBSITE_URL = "https://github.com/nuko-nova-dynamics/nuko-nova-unslop";

/** The Unslop icon, served by the Worker at /icon.png. */
export function iconsFor(origin: string): Icon[] {
  return [{ src: `${origin}/icon.png`, mimeType: "image/png", sizes: ["256x256"] }];
}

/**
 * Served content changes only on deploy, and skill files carry digests, so
 * every cacheable result may be held for an hour by any cache.
 */
export const PUBLIC_CACHE_HINT = {
  ttlMs: 60 * 60 * 1000,
  cacheScope: "public",
} as const satisfies CacheHint;

/**
 * Modern revisions the SDK handler serves through server/discover.
 * SUPPORTED_PROTOCOL_VERSIONS lists only 2025-era revisions; tests/worker.test.ts
 * checks this list against server/discover.
 */
export const MODERN_PROTOCOL_VERSIONS = ["2026-07-28"] as const;

/** Writing profiles defined by the canonical skill. */
export const PROFILES = ["balanced", "strict", "nuko-nova"] as const;

const loadSkillOutputSchema = z.object({
  name: z.string(),
  version: z.string(),
  commitSha: z.string(),
  uri: z.string(),
  digest: z.string(),
  instructions: z.string(),
  references: z.array(z.string()),
});

const readReferenceOutputSchema = z.object({
  name: z.string(),
  uri: z.string(),
  digest: z.string(),
  content: z.string(),
});

const readOnlyAnnotations = {
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: false,
} as const;

let catalogPromise: Promise<SkillCatalog> | undefined;

/**
 * The SEP-2640 skill catalog for every packaged file, built once per isolate
 * and attached to each per-request server. `strict` turns any catalog warning
 * into an error, so a skill that fails the extension's rules is never
 * silently dropped.
 */
export function loadSkillCatalog(): Promise<SkillCatalog> {
  catalogPromise ??= SkillsExtension.load(memorySkillFiles(skillFileRecord()), {
    prefix: SKILL_URI_PREFIX,
    cacheHint: PUBLIC_CACHE_HINT,
    strict: true,
  }).catch((error: unknown) => {
    catalogPromise = undefined;
    throw error;
  });
  return catalogPromise;
}

function invalidParams(message: string): ProtocolError {
  return new ProtocolError(INVALID_PARAMS, message);
}

function toolText(content: string) {
  return [{ type: "text" as const, text: content }];
}

function embeddedMarkdown(uri: string, text: string) {
  return {
    role: "user" as const,
    content: {
      type: "resource" as const,
      resource: { uri, mimeType: "text/markdown", text },
    },
  };
}

function userText(text: string) {
  return { role: "user" as const, content: { type: "text" as const, text } };
}

function findServedSkill(skills: readonly ServedSkill[], name: string): ServedSkill {
  const skill = skills.find((candidate) => candidate.name === name);
  if (!skill) {
    throw new Error(`Nuko Nova Unslop does not serve the ${name} skill`);
  }
  return skill;
}

export type NukoNovaUnslopServerOptions = {
  /** Public origin of the Worker, used for absolute icon URLs. */
  origin?: string;
};

export async function createNukoNovaUnslopServer(
  { origin }: NukoNovaUnslopServerOptions = {},
): Promise<McpServer> {
  const servedSkills = listServedSkills();
  const primary = findPrimarySkill(servedSkills);
  const superTighten = findServedSkill(servedSkills, "super-tighten");
  const catalog = await loadSkillCatalog();

  if (!primary.references.includes("tighten.md")) {
    throw new Error("Nuko Nova Unslop has no tighten.md reference");
  }

  const icons = origin ? iconsFor(origin) : undefined;

  const readReferenceInputSchema = z
    .object({
      name: z
        .enum(primary.references as [string, ...string[]])
        .describe(`A reference filename listed by ${primary.loadTool.name}`),
    })
    .strict();

  const server = new McpServer(
    {
      name: SERVER_NAME,
      title: SERVER_TITLE,
      version: primary.version,
      description: SERVER_DESCRIPTION,
      websiteUrl: WEBSITE_URL,
      ...(icons && { icons }),
    },
    {
      cacheHints: {
        "server/discover": PUBLIC_CACHE_HINT,
        "tools/list": PUBLIC_CACHE_HINT,
        "prompts/list": PUBLIC_CACHE_HINT,
        "resources/list": PUBLIC_CACHE_HINT,
        "resources/templates/list": PUBLIC_CACHE_HINT,
        "resources/read": PUBLIC_CACHE_HINT,
      },
      instructions:
        "When the user invokes Unslop or requests the Nuko Nova Unslop writing standard, call load_nuko_nova_unslop before drafting. Read a named reference only when the loaded skill routes to it (for Tighten mode, read tighten.md after loading the canonical skill). When the user invokes Super Tighten or super-tighten, call load_super_tighten for its complete standalone instructions. The unslop, tighten, and super-tighten prompts embed the same instructions. This server is read-only and never accepts user prose.",
    },
  );

  catalog.attach(server);

  for (const servedSkill of servedSkills) {
    server.registerTool(
      servedSkill.loadTool.name,
      {
        title: servedSkill.loadTool.title,
        description: servedSkill.loadTool.description,
        inputSchema: z.object({}).strict(),
        outputSchema: loadSkillOutputSchema,
        annotations: readOnlyAnnotations,
        ...(icons && { icons }),
      },
      async () => ({
        content: toolText(servedSkill.content),
        structuredContent: servedSkill.loadOutput,
      }),
    );
  }

  server.registerTool(
    "read_nuko_nova_reference",
    {
      title: "Read a Nuko Nova Unslop reference",
      description:
        "Read one supporting Nuko Nova Unslop reference named by the loaded skill. This tool does not accept prose to rewrite.",
      inputSchema: readReferenceInputSchema,
      outputSchema: readReferenceOutputSchema,
      annotations: readOnlyAnnotations,
      ...(icons && { icons }),
    },
    async ({ name }) => {
      let reference;
      try {
        reference = primary.readReference(name);
      } catch {
        throw invalidParams(`Unknown Nuko Nova Unslop reference: ${name}`);
      }

      const output = {
        name,
        uri: reference.uri,
        digest: reference.digest,
        content: reference.content,
      };

      return {
        content: toolText(reference.content),
        structuredContent: output,
      };
    },
  );

  // The SDK finds completers under `.optional()`, so the completable wraps the enum itself.
  const profileArgument = completable(
    z
      .enum(PROFILES)
      .describe("Writing profile: balanced (default), strict, or nuko-nova for Nuko Nova house copy"),
    (value) => PROFILES.filter((profile) => profile.startsWith(String(value ?? ""))),
  ).optional();

  server.registerPrompt(
    "unslop",
    {
      title: "Unslop",
      description:
        "Load the Nuko Nova Unslop writing standard and apply it to the writing in this conversation.",
      argsSchema: z.object({ profile: profileArgument }),
      ...(icons && { icons }),
    },
    ({ profile }) => ({
      description: "Nuko Nova Unslop writing standard",
      messages: [
        embeddedMarkdown(primary.uri, primary.content),
        userText(
          `Apply the Nuko Nova Unslop standard above with the ${profile ?? "balanced"} profile to the writing in this conversation. Read a supporting reference with read_nuko_nova_reference only when the skill routes to it.`,
        ),
      ],
    }),
  );

  server.registerPrompt(
    "tighten",
    {
      title: "Tighten",
      description:
        "Apply the complete Nuko Nova Unslop standard, then the Tighten compression pass, to the writing in this conversation.",
      ...(icons && { icons }),
    },
    () => {
      const tighten = primary.readReference("tighten.md");
      return {
        description: "Nuko Nova Unslop with Tighten mode",
        messages: [
          embeddedMarkdown(primary.uri, primary.content),
          embeddedMarkdown(tighten.uri, tighten.content),
          userText(
            "Apply Tighten mode to the writing in this conversation: complete the Nuko Nova Unslop workflow first, then the second-stage rules in tighten.md.",
          ),
        ],
      };
    },
  );

  server.registerPrompt(
    "super-tighten",
    {
      title: "Super Tighten",
      description:
        "Apply Super Tighten (Unslop, compression, and ASD-STE100 rules in one standalone skill) to the writing in this conversation.",
      ...(icons && { icons }),
    },
    () => ({
      description: "Super Tighten standalone skill",
      messages: [
        embeddedMarkdown(superTighten.uri, superTighten.content),
        userText("Apply Super Tighten, as defined above, to the writing in this conversation."),
      ],
    }),
  );

  return server;
}
