import { useCallback, useEffect, useState } from 'react';
import { changelogService, getApiErrorMessage } from '../services';

/**
 * Changelog 데이터를 조회하고 로딩·오류·재시도 상태를 관리하는 커스텀 훅입니다.
 *
 * @returns {{
 *   currentVersion: string,
 *   releases: Array,
 *   loading: boolean,
 *   error: string|null,
 *   retry: Function
 * }}
 */
export function useChangelog() {
  const [currentVersion, setCurrentVersion] = useState('');
  const [releases, setReleases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;

    changelogService
      .getChangelog()
      .then((data) => {
        if (cancelled) return;
        setCurrentVersion(data?.current_version || '');
        setReleases(Array.isArray(data?.releases) ? data.releases : []);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(getApiErrorMessage(err, '업데이트 내역을 불러오지 못했습니다.'));
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [reloadToken]);

  const retry = useCallback(() => {
    setLoading(true);
    setError(null);
    setReloadToken((prev) => prev + 1);
  }, []);

  return { currentVersion, releases, loading, error, retry };
}
