import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import tailwindConfig from '../tailwind.config.js';

const SRC_DIR = path.resolve(import.meta.dirname);

describe('디자인 기반 토큰 및 보일러플레이트 CSS 정리', () => {
  it('index.css의 body 및 제목(h1~h3, .font-headline) 폰트 스택이 Pretendard 한글 fallback을 포함한다', () => {
    const indexCss = fs.readFileSync(path.join(SRC_DIR, 'index.css'), 'utf-8');

    const bodyBlock = indexCss.match(/body\s*\{([^}]*)\}/);
    expect(bodyBlock).not.toBeNull();
    expect(bodyBlock[1]).toContain('Pretendard Variable');
    expect(bodyBlock[1]).toContain('Pretendard');

    const headingBlock = indexCss.match(/h1,\s*h2,\s*h3,\s*\.font-headline\s*\{([^}]*)\}/);
    expect(headingBlock).not.toBeNull();
    expect(headingBlock[1]).toContain('Pretendard Variable');
    expect(headingBlock[1]).toContain('Pretendard');
  });

  it('tailwind.config.js의 headline, body, label 폰트 패밀리가 Pretendard 한글 fallback을 포함한다', () => {
    const { fontFamily } = tailwindConfig.theme.extend;

    for (const key of ['headline', 'body', 'label']) {
      expect(fontFamily[key]).toContain('Pretendard Variable');
      expect(fontFamily[key]).toContain('Pretendard');
    }
  });

  it('index.css에 tabular-nums 기본 유틸리티 규칙이 정의되어 있다', () => {
    const indexCss = fs.readFileSync(path.join(SRC_DIR, 'index.css'), 'utf-8');
    expect(indexCss).toMatch(/\.font-tabular[\s\S]*font-variant-numeric:\s*tabular-nums/);
  });

  it('미사용 초기 Vite 보일러플레이트 CSS(App.css)가 제거되었다', () => {
    expect(fs.existsSync(path.join(SRC_DIR, 'App.css'))).toBe(false);
  });
});
