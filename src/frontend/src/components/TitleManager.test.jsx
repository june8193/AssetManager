import React from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { describe, it, expect, beforeEach } from 'vitest';
import TitleManager from './TitleManager';

describe('TitleManager', () => {
  beforeEach(() => {
    document.title = 'Default Title';
  });

  it('대시보드 경로(/)에서 타이틀을 "AssetManager - 대시보드"로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <TitleManager />
        <Routes>
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 대시보드');
  });

  it('벤치마크 경로(/benchmark)에서 타이틀을 "AssetManager - 벤치마크 비교"로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/benchmark']}>
        <TitleManager />
        <Routes>
          <Route path="/benchmark" element={<div>Benchmark</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 벤치마크 비교');
  });

  it('API 연결 관리 경로(/connection)에서 타이틀을 "AssetManager - API 연결 관리"로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/connection']}>
        <TitleManager />
        <Routes>
          <Route path="/connection" element={<div>Connection</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - API 연결 관리');
  });

  it('리스크 관리 경로(/performance)에서 타이틀을 "AssetManager - 리스크 관리"로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/performance']}>
        <TitleManager />
        <Routes>
          <Route path="/performance" element={<div>Risk Management</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 리스크 관리');
  });

  it('개인정보처리방침 경로(/privacy)에서 타이틀을 "AssetManager - 개인정보처리방침"으로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/privacy']}>
        <TitleManager />
        <Routes>
          <Route path="/privacy" element={<div>Privacy</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 개인정보처리방침');
  });

  it('서비스 약관 경로(/terms)에서 타이틀을 "AssetManager - 서비스 약관"으로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/terms']}>
        <TitleManager />
        <Routes>
          <Route path="/terms" element={<div>Terms</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 서비스 약관');
  });

  it('업데이트 내역 경로(/changelog)에서 타이틀을 "AssetManager - 업데이트 내역"으로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/changelog']}>
        <TitleManager />
        <Routes>
          <Route path="/changelog" element={<div>Changelog</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 업데이트 내역');
  });

  it('모바일 업데이트 내역 경로(/m/changelog)에서 타이틀을 "AssetManager - 업데이트 내역"으로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/m/changelog']}>
        <TitleManager />
        <Routes>
          <Route path="/m/changelog" element={<div>Mobile Changelog</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager - 업데이트 내역');
  });

  it('매핑되지 않은 알 수 없는 경로에서는 기본 타이틀인 "AssetManager"로 변경한다', () => {
    render(
      <MemoryRouter initialEntries={['/unknown']}>
        <TitleManager />
        <Routes>
          <Route path="/unknown" element={<div>Unknown</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(document.title).toBe('AssetManager');
  });
});
