import { build } from "vite";
const output = await build({
    configFile: false,
    logLevel: "silent",
    // 养成面板的导入提示依赖宿主注入的 vue-i18n。
    plugins: [{
        name: "test-host-i18n",
        resolveId(id) { if (id === "vue-i18n") return "\0test-i18n"; },
        load(id) {
            if (id === "\0test-i18n") return "export const useI18n = () => ({ t: key => key, te: () => true })";
        },
    }],
    build: {
        write: false,
        minify: false,
        target: "esnext",
        lib: { entry: "test/depot-regression.ts", formats: ["es"] },
        rolldownOptions: { external: ["node:assert/strict"] },
    },
});
await import(
    `data:text/javascript;base64,${Buffer.from((Array.isArray(output) ? output[0] : output).output[0].code).toString("base64")}`
);
