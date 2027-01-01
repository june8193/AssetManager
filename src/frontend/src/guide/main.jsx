import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import GuideApp from './GuideApp.jsx';
import './guide.css';

createRoot(document.getElementById('guide-root')).render(
  <StrictMode>
    <GuideApp />
  </StrictMode>,
);
