// @vitest-environment node
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build, resolveConfig } from 'vite';
import { afterEach, describe, expect, it } from 'vitest';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');
const viteConfigPath = path.resolve(frontendRoot, 'vite.config.js');

const tempDirs = [];

const createTempOutDir = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'am-build-version-'));
  tempDirs.push(dir);
  return dir;
};

const runProductionBuild = async (outDir) => {
  const prevNodeEnv = process.env.NODE_ENV;
  process.env.NODE_ENV = 'production';
  try {
    await build({
      configFile: viteConfigPath,
      mode: 'production',
      logLevel: 'silent',
      build: {
        outDir,
        emptyOutDir: true,
      },
    });
  } finally {
    process.env.NODE_ENV = prevNodeEnv;
  }
};

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

describe('프로덕션 빌드 버전 메타데이터(version.json) 및 번들 주입', () => {
  it('빌드 완료 시 dist/version.json이 생성되고 동일한 version과 buildId가 define 상수로 주입되며 연속 빌드 시 서로 다른 buildId가 생성된다', async () => {
    const outDir1 = createTempOutDir();
    const outDir2 = createTempOutDir();

    // 1. resolved Vite config에서 define 상수 주입 확인
    const resolved = await resolveConfig({ configFile: viteConfigPath }, 'build', 'production');
    expect(JSON.parse(resolved.define['import.meta.env.VITE_APP_VERSION'])).toMatch(/^\d+\.\d+\.\d+/);
    const definedBuildId = JSON.parse(resolved.define['import.meta.env.VITE_APP_BUILD_ID']);
    expect(typeof definedBuildId).toBe('string');
    expect(definedBuildId.length).toBeGreaterThan(0);

    // 2. 실제 프로덕션 빌드 시 dist/version.json 생성 및 번들 내 version 주입 확인
    await runProductionBuild(outDir1);

    const versionJsonPath1 = path.join(outDir1, 'version.json');
    expect(fs.existsSync(versionJsonPath1)).toBe(true);

    const metadata1 = JSON.parse(fs.readFileSync(versionJsonPath1, 'utf-8'));
    expect(metadata1.version).toMatch(/^\d+\.\d+\.\d+/);
    expect(typeof metadata1.buildId).toBe('string');
    expect(metadata1.buildId.length).toBeGreaterThan(0);
    expect(Number.isNaN(Date.parse(metadata1.builtAt))).toBe(false);

    const assetsDir1 = path.join(outDir1, 'assets');
    const jsFiles1 = fs
      .readdirSync(assetsDir1)
      .filter((file) => file.endsWith('.js'))
      .map((file) => fs.readFileSync(path.join(assetsDir1, file), 'utf-8'))
      .join('\n');
    expect(jsFiles1).toContain(metadata1.version);

    // 3. 연속 빌드 시 매번 서로 다른 고유 buildId 생성 확인
    await runProductionBuild(outDir2);

    const metadata2 = JSON.parse(fs.readFileSync(path.join(outDir2, 'version.json'), 'utf-8'));
    expect(metadata2.version).toBe(metadata1.version);
    expect(metadata2.buildId).not.toBe(metadata1.buildId);
  }, 60000);
});
