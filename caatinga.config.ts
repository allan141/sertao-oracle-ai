import { defineConfig } from "@caatinga/core";

export default defineConfig({
  project: "sertao-oracle-ai",
  defaultNetwork: "testnet",
  buildRoot: "./contracts",
  contracts: {
    climate: {
      path: "./contracts/climate",
      wasm: "./contracts/target/wasm32v1-none/release/sertao_climate.wasm",
      deployArgs: {
        admin: "${source.address}",
        // Stellar CLI decodes this JSON string against the Operators type in the WASM.
        operators: JSON.stringify({
          climate: process.env.SERTAO_TESTNET_CLIMATE_OPERATOR ?? "",
          benefits: process.env.SERTAO_TESTNET_BENEFITS_OPERATOR ?? "",
        }),
      },
    },
  },
  networks: {
    testnet: {
      rpcUrl: "https://soroban-testnet.stellar.org",
      networkPassphrase: "Test SDF Network ; September 2015",
    },
  },
  smoke: {
    reads: [
      { contract: "climate", method: "version", expect: "2" },
      { contract: "climate", method: "get_admin", expect: { matcher: "reachable" } },
      { contract: "climate", method: "get_operators", expect: { matcher: "reachable" } },
      { contract: "climate", method: "get_contract_info", expect: { matcher: "reachable" } },
    ],
  },
});
