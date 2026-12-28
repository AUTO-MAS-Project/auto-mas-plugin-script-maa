import { build } from "vite";
const output = await build({
    configFile: false,
    logLevel: "silent",
    build: {
        write: false,
        minify: false,
        lib: { entry: "test/i18n-regression.ts", formats: ["es"] },
        rolldownOptions: { external: ["node:assert/strict"] },
    },
});
await import(
    `data:text/javascript;base64,${Buffer.from((Array.isArray(output) ? output[0] : output).output[0].code).toString("base64")}`
);
