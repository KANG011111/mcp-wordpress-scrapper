#!/usr/bin/env node

const { spawn } = require("child_process");

const DEFAULT_BLOCKED_ABILITIES = ["novamira/delete-file"];
const JSON_RPC_VERSION = "2.0";

function parseAbilityList(value) {
  if (!value) {
    return [];
  }

  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

const ALLOWED_ABILITIES = new Set(
  parseAbilityList(process.env.WORDPRESS_MCP_ALLOW_ABILITIES),
);
const BLOCKED_ABILITIES = new Set([
  ...DEFAULT_BLOCKED_ABILITIES,
  ...parseAbilityList(process.env.WORDPRESS_MCP_BLOCK_ABILITIES),
]);

const child = spawn("npx", ["-y", "@automattic/mcp-wordpress-remote@latest"], {
  stdio: ["pipe", "pipe", "inherit"],
  env: process.env,
});

let upstreamBuffer = "";
let downstreamBuffer = "";

function send(stream, message) {
  stream.write(`${JSON.stringify(message)}\n`);
}

function blockedAbilityMessage(name) {
  return `Ability '${name}' is blocked by local MCP policy.`;
}

function isAbilityAllowed(name) {
  if (!name) {
    return true;
  }

  if (ALLOWED_ABILITIES.size > 0 && !ALLOWED_ABILITIES.has(name)) {
    return false;
  }

  return !BLOCKED_ABILITIES.has(name);
}

function policyDescription() {
  const messages = [];

  if (ALLOWED_ABILITIES.size > 0) {
    messages.push(
      `Allowed by local policy: ${Array.from(ALLOWED_ABILITIES).join(", ")}.`,
    );
  }

  if (BLOCKED_ABILITIES.size > 0) {
    messages.push(
      `Blocked by local policy: ${Array.from(BLOCKED_ABILITIES).join(", ")}.`,
    );
  }

  return messages.join(" ");
}

function transformUpstream(message) {
  if (message?.result?.tools && Array.isArray(message.result.tools)) {
    message.result.tools = message.result.tools.filter((tool) => {
      if (tool?.name !== "mcp-adapter-execute-ability") {
        return true;
      }

      const schema = tool.inputSchema;
      if (!schema?.properties?.name) {
        return true;
      }

      const enumValues = schema.properties.name.enum;
      if (Array.isArray(enumValues)) {
        schema.properties.name.enum = enumValues.filter(
          (name) => isAbilityAllowed(name),
        );
      }

      if (typeof schema.properties.name.description === "string") {
        const description = policyDescription();
        if (description) {
          schema.properties.name.description += ` ${description}`;
        }
      }
      return true;
    });
  }

  return message;
}

function handleDownstream(message) {
  const isBlockedExecute =
    message?.method === "tools/call" &&
    message?.params?.name === "mcp-adapter-execute-ability" &&
    !isAbilityAllowed(message?.params?.arguments?.name);

  const isBlockedInfo =
    message?.method === "tools/call" &&
    message?.params?.name === "mcp-adapter-get-ability-info" &&
    !isAbilityAllowed(message?.params?.arguments?.name);

  if (!isBlockedExecute && !isBlockedInfo) {
    send(child.stdin, message);
    return;
  }

  const blockedName = message.params.arguments.name;
  const response = {
    jsonrpc: JSON_RPC_VERSION,
    id: message.id,
    error: {
      code: -32600,
      message: blockedAbilityMessage(blockedName),
    },
  };
  send(process.stdout, response);
}

function parseBuffer(bufferRef, chunk, onMessage) {
  bufferRef.value += chunk.toString("utf8");

  while (true) {
    const newlineIndex = bufferRef.value.indexOf("\n");
    if (newlineIndex === -1) {
      return;
    }

    const line = bufferRef.value.slice(0, newlineIndex).replace(/\r$/, "");
    bufferRef.value = bufferRef.value.slice(newlineIndex + 1);

    if (!line.trim()) {
      continue;
    }

    let message;
    try {
      message = JSON.parse(line);
    } catch (error) {
      process.stderr.write(`Invalid MCP JSON line: ${error.message}\n`);
      continue;
    }

    onMessage(message);
  }
}

process.stdin.on("data", (chunk) => {
  parseBuffer({ get value() { return downstreamBuffer; }, set value(v) { downstreamBuffer = v; } }, chunk, handleDownstream);
});

child.stdout.on("data", (chunk) => {
  parseBuffer({ get value() { return upstreamBuffer; }, set value(v) { upstreamBuffer = v; } }, chunk, (message) => {
    send(process.stdout, transformUpstream(message));
  });
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 0);
});

process.on("SIGINT", () => child.kill("SIGINT"));
process.on("SIGTERM", () => child.kill("SIGTERM"));
