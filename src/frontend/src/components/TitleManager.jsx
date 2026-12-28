import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { buildTitleMap, normalizePathname } from '../constants/navigation';

const TITLE_MAP = buildTitleMap();

/**
 * 라우트 경로 변경을 감지하여 브라우저 탭 타이틀(document.title)을 업데이트하는 컴포넌트입니다.
 *
 * Returns:
 *     null: 렌더링 요소가 없는 기능성 컴포넌트
 */
const TitleManager = () => {
  const location = useLocation();

  useEffect(() => {
    const pageTitle = TITLE_MAP[normalizePathname(location.pathname)];
    if (pageTitle) {
      document.title = `AssetManager - ${pageTitle}`;
    } else {
      document.title = 'AssetManager';
    }
  }, [location]);

  return null;
};

export default TitleManager;
