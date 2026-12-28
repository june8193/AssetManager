// @vitest-environment node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');

const PRETENDARD_CSS_URL =
  'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.css';
const PRETENDARD_CSS_SHA384 =
  'sha384-2nNKoOPayicGa+aRguOQuiZP+RqQ4G3jalfDeOgftkKD7zBM2gJXTwcFqCZltdv0';

function readIndexHtml() {
  return fs.readFileSync(path.join(frontendRoot, 'index.html'), 'utf-8');
}

function parseHtmlTags(htmlText, tagName) {
  const tagRegex = new RegExp(`<${tagName}\\b([^>]*?)\\/?>`, 'gi');
  const attrRegex = /([a-zA-Z_:][\w:.-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
  const tags = [];

  for (const tagMatch of htmlText.matchAll(tagRegex)) {
    const attrs = new Map();
    for (const attrMatch of tagMatch[1].matchAll(attrRegex)) {
      const key = attrMatch[1].toLowerCase();
      const value = attrMatch[2] ?? attrMatch[3] ?? attrMatch[4] ?? '';
      attrs.set(key, value);
    }
    tags.push(attrs);
  }
  return tags;
}

describe('index.html 폰트 및 외부 리소스 보안 설정', () => {
  it('HTML 문서 루트 언어가 한국어(lang="ko")로 선언되어 있어야 한다', () => {
    const htmlTags = parseHtmlTags(readIndexHtml(), 'html');

    expect(htmlTags).toHaveLength(1);
    expect(htmlTags[0].get('lang')).toBe('ko');
  });

  it('미사용 Material Symbols Outlined 스타일시트가 제거되어 있어야 한다', () => {
    const links = parseHtmlTags(readIndexHtml(), 'link');

    expect(links.some((attrs) => attrs.get('href')?.includes('Material+Symbols+Outlined'))).toBe(
      false,
    );
  });

  it('Google Fonts 출처(fonts.googleapis.com, fonts.gstatic.com)에 preconnect가 설정되어 있어야 한다', () => {
    const preconnectLinks = parseHtmlTags(readIndexHtml(), 'link').filter(
      (attrs) => attrs.get('rel') === 'preconnect',
    );

    const googleApis = preconnectLinks.find(
      (attrs) => attrs.get('href') === 'https://fonts.googleapis.com',
    );
    const googleStatic = preconnectLinks.find(
      (attrs) => attrs.get('href') === 'https://fonts.gstatic.com',
    );

    expect(googleApis).toBeDefined();
    expect(googleStatic).toBeDefined();
    expect(googleStatic.has('crossorigin')).toBe(true);
  });

  it('문서 기본 Referrer-Policy 메타 태그가 strict-origin-when-cross-origin으로 선언되어 있어야 한다', () => {
    const referrerMeta = parseHtmlTags(readIndexHtml(), 'meta').find(
      (attrs) => attrs.get('name') === 'referrer',
    );

    expect(referrerMeta).toBeDefined();
    expect(referrerMeta.get('content')).toBe('strict-origin-when-cross-origin');
  });

  it('Pretendard v1.3.9 고정 버전 CSS 링크에 검증된 SHA-384 SRI, crossorigin, referrerpolicy가 적용되어 있어야 한다', () => {
    const pretendardLink = parseHtmlTags(readIndexHtml(), 'link').find(
      (attrs) =>
        attrs.get('rel') === 'stylesheet' && attrs.get('href')?.includes('pretendard'),
    );

    expect(pretendardLink).toBeDefined();
    expect(pretendardLink.get('href')).toBe(PRETENDARD_CSS_URL);
    expect(pretendardLink.get('integrity')).toBe(PRETENDARD_CSS_SHA384);
    expect(pretendardLink.get('crossorigin')).toBe('anonymous');
    expect(pretendardLink.get('referrerpolicy')).toBe('no-referrer');
  });
});
