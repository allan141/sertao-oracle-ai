import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [command, mode, ...args] = process.argv.slice(2);
const { SERTAO_UPGRADE_STELLAR: stellar, SERTAO_UPGRADE_WASM: wasm,
  SERTAO_UPGRADE_HASH: expectedHash, SERTAO_UPGRADE_CONTRACT: contract,
  SERTAO_UPGRADE_GUARD: audit } = process.env;
const admin = "sertao-testnet-admin";
const uploader = "sertao-testnet-wasm-uploader";
const rpc = "https://soroban-testnet.stellar.org";
const passphrase = "Test SDF Network ; September 2015";

function expect(condition, message) {
  if (!condition) throw new Error(message);
}

function parse(options) {
  expect(options.length % 2 === 0, "unexpected CLI arguments");
  const flags = new Map();
  for (let i = 0; i < options.length; i += 2) {
    expect(!flags.has(options[i]), "duplicate CLI option");
    flags.set(options[i], options[i + 1]);
  }
  return flags;
}

function run(argv, phase) {
  const result = spawnSync(stellar, argv, { encoding: "utf8", windowsHide: true, maxBuffer: 1024 * 1024 });
  const output = (result.stdout ?? "") + (result.stderr ?? "");
  if (phase) {
    const hashes = [...new Set([...output.matchAll(/Transaction hash is ([a-f0-9]{64})/gi)].map(match => match[1]))];
    writeFileSync(join(audit, phase + ".json"), JSON.stringify({ exitCode: result.status, hashes }), { flag: "wx" });
  }
  if (result.stdout) process.stdout.write(result.stdout);
  if (result.stderr) process.stderr.write(result.stderr);
  return result.status ?? 1;
}

try {
  if ((command === "--version" || command === "-V" || command === "version") && !mode) {
    process.exitCode = run([command]);
  } else if (command === "contract" && ["build", "deploy", "invoke"].includes(mode) &&
             args.length === 1 && args[0] === "--help") {
    process.exitCode = run([command, mode, "--help"]);
  } else {
    expect(command === "contract" && (mode === "upload" || mode === "invoke"), "unsupported Stellar command");
    expect(/^[0-9a-f]{64}$/.test(expectedHash ?? "") && /^C[A-Z2-7]{55}$/.test(contract ?? ""), "missing upgrade scope");
    const separator = args.indexOf("--");
    const flags = parse(separator === -1 ? args : args.slice(0, separator));
    if (flags.has("--network")) {
      expect(flags.get("--network") === "testnet", "unexpected network");
      flags.delete("--network");
    } else {
      expect(flags.get("--rpc-url") === rpc && flags.get("--network-passphrase") === passphrase, "unexpected Testnet RPC");
      flags.delete("--rpc-url");
      flags.delete("--network-passphrase");
    }
    expect(flags.get("--source-account") === admin, "unexpected Caatinga source");
    flags.delete("--source-account");
    const network = ["--rpc-url", rpc, "--network-passphrase", passphrase];
    if (mode === "upload") {
      expect(separator === -1 && flags.size === 1 && flags.has("--wasm"), "unexpected upload arguments");
      const path = realpathSync(flags.get("--wasm"));
      expect(path === realpathSync(wasm) && createHash("sha256").update(readFileSync(path)).digest("hex") === expectedHash,
        "the upload differs from the inspected WASM");
      writeFileSync(join(audit, "upload.started"), expectedHash, { flag: "wx" });
      process.exitCode = run(["contract", "upload", "--wasm", path, "--source-account", uploader, ...network], "upload");
    } else {
      const [entrypoint, option, hash, ...extra] = args.slice(separator + 1);
      expect(separator >= 0 && flags.size === 1 && flags.get("--id") === contract &&
        entrypoint === "upgrade" && option === "--new_wasm_hash" && hash === expectedHash &&
        extra.length === 0, "unexpected administrative invocation");
      expect(JSON.parse(readFileSync(join(audit, "upload.json"), "utf8")).exitCode === 0, "missing successful upload");
      // A timeout can conceal a successful send. Prevent Caatinga from spawning a second admin invocation.
      writeFileSync(join(audit, "invoke.started"), expectedHash, { flag: "wx" });
      process.exitCode = run(["contract", "invoke", "--id", contract, "--source-account", admin, ...network,
        "--", "upgrade", option, expectedHash], "invoke");
    }
  }
} catch {
  console.error("Stellar upgrade guard stopped this command. Inspect the ledger before any further attempt.");
  process.exitCode = 1;
}
