// @vitest-environment node
import { Buffer } from 'node:buffer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import { build } from 'vite';
import { afterEach, describe, expect, it } from 'vitest';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');
const viteConfigPath = path.resolve(frontendRoot, 'vite.config.js');

const tempDirs = [];

const createTempOutDir = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'am-bundle-split-'));
  tempDirs.push(dir);
  return dir;
};

const runProductionBuild = async (outDir) => {
  const prevNodeEnv = process.env.NODE_ENV;
  process.env.NODE_ENV = 'production';
  try {
    return await build({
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

function findChunkContainingPackage(chunks, packagePattern) {
  return chunks.find((chunk) =>
    chunk.moduleIds.some((moduleId) => packagePattern.test(moduleId.replace(/\\/g, '/'))),
  );
}

function collectStaticImportClosure(entryChunk, chunks) {
  const chunkByFileName = new Map(chunks.map((chunk) => [chunk.fileName, chunk]));
  const visited = new Set();
  const stack = [...(entryChunk.imports ?? [])];

  while (stack.length > 0) {
    const fileName = stack.pop();
    if (visited.has(fileName)) {
      continue;
    }
    visited.add(fileName);
    const nextChunk = chunkByFileName.get(fileName);
    if (nextChunk?.imports) {
      stack.push(...nextChunk.imports);
    }
  }
  return visited;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

describe('프로덕션 빌드 코드 스플리팅 및 벤더 청킹 계약', () => {
  it('초기 엔트리 번들이 1.5 MB 단일 번들에서 분할되고 React·Recharts·Framer Motion이 각각 별도 청크로 분리되며 PWA 프리캐시가 생성된다', async () => {
    const outDir = createTempOutDir();
    const buildOutput = await runProductionBuild(outDir);
    const outputs = Array.isArray(buildOutput) ? buildOutput : [buildOutput];
    const chunks = outputs
      .flatMap((result) => result.output ?? [])
      .filter((item) => item.type === 'chunk');

    const entryChunk = chunks.find((chunk) => chunk.isEntry && chunk.name === 'main');
    expect(entryChunk).toBeDefined();

    // 기존 1.5 MB 단일 번들 해소 및 라우트별 다중 청크 분할 검증
    const entryBytes = Buffer.byteLength(entryChunk.code, 'utf-8');
    expect(entryBytes).toBeLessThan(500 * 1024);
    expect(chunks.length).toBeGreaterThanOrEqual(15);

    const largestChunkBytes = Math.max(
      ...chunks.map((chunk) => Buffer.byteLength(chunk.code, 'utf-8')),
    );
    expect(largestChunkBytes).toBeLessThan(750 * 1024);

    // 핵심 벤더(React, Recharts, Framer Motion)가 엔트리와 분리된 별도 청크로 번들링되는지 검증
    const reactChunk = findChunkContainingPackage(chunks, /\/node_modules\/react-dom\//);
    const rechartsChunk = findChunkContainingPackage(chunks, /\/node_modules\/recharts\//);
    const motionChunk = findChunkContainingPackage(chunks, /\/node_modules\/framer-motion\//);

    expect(reactChunk).toBeDefined();
    expect(rechartsChunk).toBeDefined();
    expect(motionChunk).toBeDefined();

    expect(reactChunk.fileName).not.toBe(entryChunk.fileName);
    expect(rechartsChunk.fileName).not.toBe(entryChunk.fileName);
    expect(motionChunk.fileName).not.toBe(entryChunk.fileName);
    expect(new Set([reactChunk.fileName, rechartsChunk.fileName, motionChunk.fileName]).size).toBe(3);

    // 엔트리 청크가 Recharts/Framer Motion을 직·간접적으로 정적 import하지 않아 초기 진입 시 로드하지 않음
    const staticImports = collectStaticImportClosure(entryChunk, chunks);
    expect(staticImports.has(reactChunk.fileName)).toBe(true);
    expect(staticImports.has(rechartsChunk.fileName)).toBe(false);
    expect(staticImports.has(motionChunk.fileName)).toBe(false);

    // PWA 서비스 워커 산출물과 프리캐시 목록에 분할 청크가 정상 반영되는지 검증
    const swPath = path.join(outDir, 'sw.js');
    expect(fs.existsSync(swPath)).toBe(true);
    const swContent = fs.readFileSync(swPath, 'utf-8');
    expect(swContent).toContain(entryChunk.fileName);
    expect(swContent).toContain(reactChunk.fileName);
  }, 60000);
});
