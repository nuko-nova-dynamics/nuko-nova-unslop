import { Client, InMemoryTransport, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { z } from "zod";

import worker from "../src/index";
import { createNukoNovaUnslopServer, PROFILES } from "../src/server";
import { getPrimarySkill, getSkillCatalog, listAllSkillResources, listServedSkills } from "../src/skill-package";
import { sha256Digest } from "./skill-sources";

const skillEntrySchema = z.object({
  uri: z.string(),
  frontmatter: z.record(z.string(), z.unknown()),
  resources: z.array(z.object({ uri: z.string(), digest: z.string() }).loose()),
}).loose();

const skillsListResultSchema = z.object({
  skills: z.array(skillEntrySchema),
  nextCursor: z.string().optional(),
}).loose();

const skillGetResultSchema = z.object({ skill: skillEntrySchema }).loose();

const directoryReadResultSchema = z.object({
  resources: z.array(z.object({ uri: z.string() }).loose()),
}).loose();

const ERAS = [
  { era: "2025-11-25 (legacy)", versionNegotiation: { mode: "legacy" as const } },
  { era: "2026-07-28 (modern)", versionNegotiation: { mode: { pin: "2026-07-28" } } },
];

const ORIGIN = "https://unslop.example.test";

const executionContext = {
  passThroughOnException() {},
  waitUntil() {},
} as unknown as ExecutionContext;

/** Connects a client to the Worker's /mcp route, the path ChatGPT and other remote clients use. */
async function connect(
  versionNegotiation: (typeof ERAS)[number]["versionNegotiation"],
): Promise<Client> {
  const transport = new StreamableHTTPClientTransport(new URL(`${ORIGIN}/mcp`), {
    fetch: (input, init) => worker.fetch(new Request(input, init), {}, executionContext),
  });
  const client = new Client(
    { name: "nuko-nova-unslop-test", version: "1.0.0" },
    { versionNegotiation },
  );
  await client.connect(transport);
  return client;
}

function sortedByUri<T extends { uri: string }>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => a.uri.localeCompare(b.uri));
}

describe.each(ERAS)("Nuko Nova Unslop MCP server over $era", ({ versionNegotiation }) => {
  let client: Client;

  beforeEach(async () => {
    client = await connect(versionNegotiation);
  });

  afterEach(async () => {
    await client.close();
  });

  it("advertises the Skills extension with directory reads and read-only instructions", () => {
    expect(client.getServerCapabilities()?.extensions).toEqual({
      "io.modelcontextprotocol/skills": { directoryRead: true },
    });
    expect(client.getServerCapabilities()?.prompts).toBeDefined();
    expect(client.getServerCapabilities()?.completions).toBeDefined();
    expect(client.getServerVersion()).toMatchObject({
      name: "nuko-nova-unslop",
      title: "Unslop",
      version: getPrimarySkill().version,
      websiteUrl: "https://github.com/nuko-nova-dynamics/nuko-nova-unslop",
    });
    expect(client.getInstructions()).toContain("never accepts user prose");
    expect(client.getInstructions()).toContain("invokes Unslop");
    expect(client.getInstructions()).toContain("load_super_tighten");
  });

  it("lists both skills with the same files and digests as the generated package", async () => {
    const listResult = await client.request(
      { method: "skills/list", params: {} },
      skillsListResultSchema,
    );
    const expected = getSkillCatalog().skills;

    expect(sortedByUri(listResult.skills).map((entry) => entry.uri)).toEqual(sortedByUri(expected).map((entry) => entry.uri));
    for (const entry of listResult.skills) {
      const wanted = expected.find((candidate) => candidate.uri === entry.uri)!;
      expect(entry.frontmatter).toMatchObject(wanted.frontmatter);
      expect(sortedByUri(entry.resources).map(({ uri, digest }) => ({ uri, digest }))).toEqual(sortedByUri(wanted.resources));

      const getResult = await client.request(
        { method: "skills/get", params: { uri: entry.uri } },
        skillGetResultSchema,
      );
      expect(getResult.skill).toEqual(entry);
    }
  });

  it.each([
    "skill://nuko-nova-unslop/unknown/SKILL.md",
    "skill://nuko-nova-unslop/super-tighten/references/tighten.md",
    "skill://nuko-nova-unslop/nuko-nova-unslop/references/tighten.md",
    "skill://nuko-nova-unslop/super-tighten/SKILL.md/extra",
  ])("rejects a URI that is not a skill: %s", async (uri) => {
    await expect(client.request(
      { method: "skills/get", params: { uri } },
      skillGetResultSchema,
    )).rejects.toMatchObject({ code: -32602 });
  });

  it("returns every declared skill file with matching text and digest", async () => {
    const listResult = await client.request(
      { method: "skills/list", params: {} },
      skillsListResultSchema,
    );
    const declaredResources = listResult.skills.flatMap((entry) => entry.resources);
    expect(declaredResources).toHaveLength(listAllSkillResources().length);

    for (const resource of declaredResources) {
      const expected = listAllSkillResources().find(({ uri }) => uri === resource.uri)!;
      const result = await client.readResource({ uri: resource.uri });
      expect(result.contents).toHaveLength(1);
      const content = result.contents[0]!;
      if (!("text" in content)) throw new Error("Expected a text skill resource");
      expect(content).toMatchObject({ uri: resource.uri, text: expected.content });
      expect(await sha256Digest(content.text)).toBe(resource.digest);
    }
  });

  it("lists each skill's SKILL.md and reads skill directories", async () => {
    const { resources } = await client.listResources();
    expect(resources.map(({ uri }) => uri).sort()).toEqual(listServedSkills().map(({ uri }) => uri).sort());

    const directory = await client.request(
      {
        method: "resources/directory/read",
        params: { uri: "skill://nuko-nova-unslop/nuko-nova-unslop/references" },
      },
      directoryReadResultSchema,
    );
    expect(directory.resources.map(({ uri }) => uri).sort()).toEqual(
      getPrimarySkill().references.map((name) => `skill://nuko-nova-unslop/nuko-nova-unslop/references/${name}`).sort(),
    );
  });

  it("does not resolve cross-package or arbitrary resource paths", async () => {
    await expect(client.readResource({ uri: "skill://nuko-nova-unslop/super-tighten/references/tighten.md" })).rejects.toBeDefined();
    await expect(client.readResource({ uri: "skill://nuko-nova-unslop/nuko-nova-unslop/../../AGENTS.md" })).rejects.toBeDefined();
    await expect(client.readResource({ uri: "file:///etc/passwd" })).rejects.toBeDefined();
  });

  it("offers only package-loading tools and accepts no writing input", async () => {
    const { tools } = await client.listTools();

    expect(tools.map((tool) => tool.name)).toEqual([
      "load_nuko_nova_unslop",
      "load_super_tighten",
      "read_nuko_nova_reference",
    ]);
    for (const tool of tools) {
      expect(tool.annotations).toMatchObject({
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      });
      expect(tool.outputSchema).toBeDefined();
      if (tool.name.startsWith("load_")) {
        expect(tool.inputSchema).toMatchObject({
          type: "object",
          properties: {},
          additionalProperties: false,
        });
      }
    }
    expect(JSON.stringify(tools)).not.toContain("text_to_rewrite");
    expect(JSON.stringify(tools)).not.toContain("user_prose");
    expect(tools[0]?.title).toBe("Load Unslop");
    expect(tools[0]?.description).toContain("@Unslop");
  });

  it("loads the standard and allows only named package references", async () => {
    const loaded = await client.callTool({ name: "load_nuko_nova_unslop", arguments: {} });

    expect(loaded.isError).not.toBe(true);
    expect(loaded.content).toEqual([{ type: "text", text: getPrimarySkill().content }]);

    const reference = await client.callTool({
      name: "read_nuko_nova_reference",
      arguments: { name: "tighten.md" },
    });
    expect(reference.isError).not.toBe(true);
    expect(reference.content).toEqual([{ type: "text", text: getPrimarySkill().readReference("tighten.md").content }]);

    const rejected = await client.callTool({
      name: "read_nuko_nova_reference",
      arguments: { name: "../../AGENTS.md" },
    });
    expect(rejected.isError).toBe(true);
  });

  it.each(
    listServedSkills().flatMap((skill) =>
      [{}, undefined].map((arguments_) => [skill.loadTool.name, arguments_, skill] as const),
    ),
  )("%s loads the entire skill in one response with arguments %j", async (name, arguments_, skill) => {
    const loaded = await client.callTool({ name, arguments: arguments_ });

    expect(loaded.isError).not.toBe(true);
    expect(loaded.content).toEqual([{ type: "text", text: skill.content }]);
    expect(loaded.structuredContent).toEqual(skill.loadOutput);
  });

  it.each(listServedSkills().map((skill) => skill.loadTool.name))("rejects prose and any extra argument on %s", async (name) => {
    for (const arguments_ of [{ prose: "Rewrite this" }, { name: "tighten.md" }, { skill: "nuko-nova-unslop" }]) {
      const result = await client.callTool({ name, arguments: arguments_ });
      expect(result.isError).toBe(true);
      expect(result.structuredContent).toBeUndefined();
    }
  });

  it("offers unslop, tighten, and super-tighten prompts that take no prose", async () => {
    const { prompts } = await client.listPrompts();

    expect(prompts.map((prompt) => prompt.name)).toEqual(["unslop", "tighten", "super-tighten"]);
    expect(prompts[0]?.arguments).toEqual([
      expect.objectContaining({ name: "profile", required: false }),
    ]);
    expect(prompts[1]?.arguments ?? []).toEqual([]);
    expect(prompts[2]?.arguments ?? []).toEqual([]);
  });

  it("embeds the skill files in each prompt", async () => {
    const primary = getPrimarySkill();
    const superTighten = listServedSkills().find((skill) => skill.name === "super-tighten")!;
    const tighten = primary.readReference("tighten.md");

    const unslop = await client.getPrompt({ name: "unslop", arguments: { profile: "strict" } });
    expect(unslop.messages[0]?.content).toEqual({
      type: "resource",
      resource: { uri: primary.uri, mimeType: "text/markdown", text: primary.content },
    });
    expect(JSON.stringify(unslop.messages[1]?.content)).toContain("strict profile");

    const defaultProfile = await client.getPrompt({ name: "unslop" });
    expect(JSON.stringify(defaultProfile.messages[1]?.content)).toContain("balanced profile");

    const tightened = await client.getPrompt({ name: "tighten" });
    expect(tightened.messages.map((message) => message.content.type)).toEqual(["resource", "resource", "text"]);
    expect(tightened.messages[1]?.content).toMatchObject({ resource: { uri: tighten.uri, text: tighten.content } });

    const superTightened = await client.getPrompt({ name: "super-tighten" });
    expect(superTightened.messages[0]?.content).toMatchObject({
      resource: { uri: superTighten.uri, text: superTighten.content },
    });

    await expect(client.getPrompt({ name: "unslop", arguments: { profile: "casual" } })).rejects.toBeDefined();
  });

  it("completes the profile argument", async () => {
    const all = await client.complete({
      ref: { type: "ref/prompt", name: "unslop" },
      argument: { name: "profile", value: "" },
    });
    expect(all.completion.values).toEqual([...PROFILES]);

    const strict = await client.complete({
      ref: { type: "ref/prompt", name: "unslop" },
      argument: { name: "profile", value: "st" },
    });
    expect(strict.completion.values).toEqual(["strict"]);
  });
});

describe("Nuko Nova Unslop MCP server metadata", () => {
  it("serves icons from the Worker's own origin", async () => {
    const client = await connect(ERAS[1]!.versionNegotiation);
    try {
      const icon = { src: `${ORIGIN}/icon.png`, mimeType: "image/png", sizes: ["256x256"] };
      expect(client.getServerVersion()?.icons).toEqual([icon]);
      const { tools } = await client.listTools();
      expect(tools.every((tool) => JSON.stringify(tool.icons) === JSON.stringify([icon]))).toBe(true);
      const { prompts } = await client.listPrompts();
      expect(prompts.every((prompt) => JSON.stringify(prompt.icons) === JSON.stringify([icon]))).toBe(true);
    } finally {
      await client.close();
    }
  });

  it("omits icons when built without an origin", async () => {
    const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
    const client = new Client({ name: "nuko-nova-unslop-test", version: "1.0.0" });
    const server = await createNukoNovaUnslopServer();
    await Promise.all([server.connect(serverTransport), client.connect(clientTransport)]);
    try {
      expect(client.getServerVersion()?.icons).toBeUndefined();
      const { tools } = await client.listTools();
      expect(tools.every((tool) => tool.icons === undefined)).toBe(true);
    } finally {
      await Promise.allSettled([client.close(), server.close()]);
    }
  });
});
