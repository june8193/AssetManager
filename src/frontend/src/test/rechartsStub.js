import React from 'react';

const DEFAULT_MOCK_WIDTH = 800;
const DEFAULT_MOCK_HEIGHT = 400;

/**
 * JSDOM/happy-dom 환경에서 Recharts ResponsiveContainer 크기 계산 경고를 방지하는 공통 스텁.
 */
export function MockResponsiveContainer({
  children,
  width = DEFAULT_MOCK_WIDTH,
  height = DEFAULT_MOCK_HEIGHT,
}) {
  const w = typeof width === 'number' ? width : DEFAULT_MOCK_WIDTH;
  const h = typeof height === 'number' ? height : DEFAULT_MOCK_HEIGHT;

  let childNode;
  if (typeof children === 'function') {
    childNode = children({ width: w, height: h });
  } else if (React.isValidElement(children)) {
    childNode = React.cloneElement(children, { width: w, height: h });
  } else {
    childNode = children;
  }

  return React.createElement(
    'div',
    {
      style: { width: w, height: h },
      className: 'recharts-responsive-container',
    },
    childNode
  );
}
