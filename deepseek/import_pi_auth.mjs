#!/usr/bin/env node

import { createRequire } from "node:module";
import { chmod, readFile, rename, rm, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(here, "install", "package.json"));
const { parseDocument } = require("yaml");

const provider = process.argv[2] ?? "openai-codex";
const source = resolve(process.argv[3] ?? join(here, "auth.json"));
const destination = resolve(
  process.argv[4] ?? join(here, "home", ".credentials.yaml"),
);

const sourceAuth = JSON.parse(await readFile(source, "utf8"));
const grant = sourceAuth[provider];
if (
  grant?.type !== "oauth" ||
  typeof grant.access !== "string" ||
  typeof grant.refresh !== "string" ||
  typeof grant.expires !== "number"
) {
  throw new Error(`auth.json has no complete ${provider} OAuth grant`);
}

const document = parseDocument(await readFile(destination, "utf8"), {
  prettyErrors: false,
  uniqueKeys: true,
});
if (document.errors.length > 0) {
  throw new Error("the DSH credential document is invalid");
}
const root = document.toJS() ?? {};
if (root.version !== 1) {
  throw new Error("the DSH credential document is not version 1");
}

document.setIn(["records", `llm-pi-ai/${provider}`], {
  kind: "grant",
  payload: grant,
});

const temporary = `${destination}.import-${process.pid}`;
await writeFile(temporary, String(document), { mode: 0o600 });
await chmod(temporary, 0o600);
await rename(temporary, destination);
await rm(source);

console.log(`Imported ${provider} OAuth grant into the DSH credential store.`);
console.log("Removed the temporary pi-ai auth.json copy.");
