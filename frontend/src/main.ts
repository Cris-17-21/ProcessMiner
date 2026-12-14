import { bootstrapApplication } from '@angular/platform-browser';
import { provideAnimationsAsync } from '@angular/platform-browser/animations/async';
import { providePrimeNG } from 'primeng/config';
import Aura from '@primeuix/themes/aura';
import { App } from './app';
import { loadWebConfig } from './web-session';

loadWebConfig().then(() => bootstrapApplication(App, {providers: [
  provideAnimationsAsync(),
  providePrimeNG({theme: {preset: Aura, options: {darkModeSelector: false}}}),
 ]})).catch(error => {
  const root = document.querySelector('pm-root');
  if (root) root.textContent = 'ProcessMiner no pudo iniciar. Revisa la configuración del sitio.';
  console.error(error);
});
