import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { ShanhaiErrorBoundary } from './pwa/errorBoundary';
import { initPwaSupport } from './pwa/registerSw';
import './styles/theme.css';
import './styles/layout.css';
import './styles/components.css';

initPwaSupport();

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ShanhaiErrorBoundary>
      <App />
    </ShanhaiErrorBoundary>
  </React.StrictMode>
);
