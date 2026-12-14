import { Component, computed, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import {
  LucideAngularModule, Workflow, LayoutDashboard, Network, Files, ScanLine, Upload, ArrowUpRight,
  Layers, Clock3, Repeat2, Database, ChevronRight, X, FileSpreadsheet, Play, CircleHelp,
} from 'lucide-angular';
import { analyzeFile, copilotAvailable, readCase, restoreAnalysis, RequestError, CaseDetail, Results } from './api';
import { ProcessGraph } from './graph';
import { Copilot } from './copilot';
import { Bottlenecks } from './bottlenecks';
import { Conformance } from './conformance';
import { Simulation } from './simulation';
import { signInWeb, signOutWeb, webConfig, webToken } from './web-session';

const LAST_ANALYSIS_KEY = 'processminer:last-analysis:v1';

const fields = [
  {key: 'case_id', label: 'ID del caso'},
  {key: 'activity', label: 'Actividad'},
  {key: 'timestamp', label: 'Fecha y hora'},
] as const;

@Component({
  selector: 'pm-root',
  imports: [ButtonModule, LucideAngularModule, ProcessGraph, Copilot, Bottlenecks, Conformance, Simulation],
  templateUrl: './app.html',
  host: {'(window:hashchange)': 'syncView()', '(window:processminer:session-expired)': 'webLogout()'},
})
export class App {
  readonly icons = {Workflow, LayoutDashboard, Network, Files, ScanLine, Upload, ArrowUpRight,
    Layers, Clock3, Repeat2, Database, ChevronRight, X, FileSpreadsheet, Play, CircleHelp};
  readonly pages = [
    {id: "inicio", label: "Resumen", title: "Explorador de procesos", icon: LayoutDashboard,
     description: "Visualiza el proceso y consulta los indicadores del análisis."},
    {id: "mapa", label: "Mapa de proceso", title: "Mapa del proceso", icon: Network,
     description: "Explora cómo se conectan las actividades del registro."},
    {id: "variantes", label: "Variantes", title: "Variantes del proceso", icon: Files,
     description: "Compara las secuencias observadas y su duración."},
    {id: "cuellos", label: "Cuellos de botella", title: "Cuellos de botella", icon: Clock3,
     description: "Compara la espera típica y el tiempo acumulado, y abre los casos que explican cada transición."},
    {id: "conformidad", label: "Conformidad", title: "Conformidad del proceso", icon: ScanLine,
     description: "Define las reglas que debe seguir el proceso y revisa los casos que no las cumplen."},
    {id: "simulacion", label: "Simulación", title: "Simulación de escenarios", icon: Repeat2,
     description: "Compara cómo cambia la duración media al reasignar casos entre variantes."},
    {id: "hallazgos", label: "Hallazgos", title: "Hallazgos del análisis", icon: ScanLine,
     description: "Consulta señales del proceso y abre los casos que las sustentan."},
    {id: "copiloto", label: "Copiloto", title: "Copiloto", icon: CircleHelp,
     description: "Pregunta sobre este análisis y consulta su evidencia."},
  ];
  readonly view = signal('inicio');
  readonly page = computed(() => this.pages.find(item => item.id === this.view()) ?? this.pages[0]);

  syncView() {
    const id = window.location.hash.slice(1);
    this.view.set(this.pages.some(page => page.id === id) ? id : 'inicio');
    window.scrollTo(0, 0);
  }

  readonly fields = fields;
  readonly result = signal<Results | null>(null);
  readonly busy = signal(false);
  readonly restoring = signal(false);
  readonly error = signal('');
  readonly file = signal<File | null>(null);
  readonly activeFile = signal('');
  readonly headers = signal<string[]>([]);
  readonly mapping = signal({case_id: '', activity: '', timestamp: ''});
  readonly zone = signal('');
  readonly detail = signal<CaseDetail | null>(null);
  readonly caseLoading = signal(false);
  readonly caseError = signal('');
  readonly highlightedEvent = signal<number | undefined>(undefined);
  readonly activityLabels = computed(() => this.result()?.graph.nodes.map(node => node.id) ?? []);
  readonly insight = computed(() => this.result()?.insights[0]);
  private readonly number = new Intl.NumberFormat('es-PE', {maximumFractionDigits: 2});

  readonly cloudCopilot = signal(false);
  readonly webMode = webConfig() !== null;
  readonly signedIn = signal(!this.webMode || !!webToken());
  readonly loginBusy = signal(false);
  readonly loginError = signal('');

  constructor() {
    this.syncView();
    if (this.signedIn()) void this.resume();
    void copilotAvailable().then(enabled => this.cloudCopilot.set(enabled));
  }

  async webLogin(username: string, password: HTMLInputElement) {
    if (this.loginBusy()) return;
    this.loginBusy.set(true);
    this.loginError.set('');
    const value = password.value;
    password.value = '';
    try {
      await signInWeb(username.trim(), value);
      this.signedIn.set(true);
      this.error.set('');
      await this.resume();
    } catch (error) {
      this.loginError.set(this.message(error));
    } finally {
      this.loginBusy.set(false);
    }
  }

  webLogout() {
    if (!this.webMode) return;
    signOutWeb();
    this.clearSavedAnalysis();
    this.result.set(null);
    this.activeFile.set('');
    this.signedIn.set(false);
  }

  private async resume() {
    const saved = this.readSavedAnalysis();
    if (!saved) return;
    this.restoring.set(true);
    try {
      const result = await restoreAnalysis(saved.id);
      this.result.set(result);
      this.activeFile.set(saved.fileName);
    } catch (error) {
      if (error instanceof RequestError && [404, 409].includes(error.status)) {
        this.clearSavedAnalysis();
      } else {
        this.error.set('No se pudo recuperar el último análisis. Puedes recargar o iniciar uno nuevo.');
      }
    } finally {
      this.restoring.set(false);
    }
  }

  private readSavedAnalysis(): {id: string; fileName: string} | null {
    try {
      const raw = localStorage.getItem(LAST_ANALYSIS_KEY);
      if (!raw) return null;
      const item = JSON.parse(raw);
      if (typeof item?.id === 'string' && /^[a-f0-9]{32}$/.test(item.id)
          && typeof item.fileName === 'string') return item;
    } catch { /* Storage can be unavailable or contain invalid data. */ }
    this.clearSavedAnalysis();
    return null;
  }

  private clearSavedAnalysis() {
    try { localStorage.removeItem(LAST_ANALYSIS_KEY); } catch { /* Optional browser storage. */ }
  }

  selectDemo(select: HTMLSelectElement) {
    const chosen = select.value;
    select.value = '';
    if (chosen) void this.demo(chosen);
  }

  format(value: number) { return this.number.format(value); }

  async demo(process = 'purchases') {
    if (this.busy() || this.restoring()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const name = process === 'support' ? 'demo_support.csv' : 'demo_purchases.csv';
      const response = await fetch('/demo/' + name);
      if (!response.ok) throw new Error('El CSV de muestra no está disponible.');
      await this.run(new File([await response.blob()], name, {type: 'text/csv'}),
        {case_id: 'case_id', activity: 'activity', timestamp: 'timestamp'}, '');
    } catch (error) {
      this.error.set(this.message(error));
    } finally {
      this.busy.set(false);
    }
  }

  async choose(input: HTMLInputElement, dialog: HTMLDialogElement) {
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    this.error.set('');
    try {
      if (!file.size || file.size > 10 * 1024 * 1024) throw new Error('Selecciona un CSV de hasta 10 MiB.');
      const {default: Papa} = await import('papaparse');
      const preview = Papa.parse<string[]>(await file.slice(0, 65536).text(), {preview: 1, delimiter: ','});
      const headers = preview.data[0] ?? [];
      if (!headers.length || headers.some(header => !header.trim()) || new Set(headers).size !== headers.length) {
        throw new Error('El CSV debe tener encabezados únicos y sin columnas vacías.');
      }
      this.file.set(file);
      this.headers.set(headers);
      this.mapping.set({
        case_id: headers.includes('case_id') ? 'case_id' : '',
        activity: headers.includes('activity') ? 'activity' : '',
        timestamp: headers.includes('timestamp') ? 'timestamp' : '',
      });
      this.zone.set('');
      dialog.showModal();
    } catch (error) { this.error.set(this.message(error)); }
  }

  setColumn(key: typeof fields[number]['key'], value: string) {
    this.mapping.update(mapping => ({...mapping, [key]: value}));
  }

  canRun() {
    const columns = Object.values(this.mapping());
    return columns.every(Boolean) && new Set(columns).size === columns.length;
  }

  async submit(dialog: HTMLDialogElement) {
    const file = this.file();
    if (!file || !this.canRun() || this.busy()) return;
    dialog.close();
    this.error.set('');
    this.busy.set(true);
    try { await this.run(file, this.mapping(), this.zone().trim()); }
    catch (error) { this.error.set(this.message(error)); }
    finally { this.busy.set(false); }
  }

  private async run(file: File, mapping: ReturnType<App['mapping']>, zone: string) {
    const result = await analyzeFile(file, mapping, zone);
    this.result.set(result);
    this.activeFile.set(file.name);
    try {
      localStorage.setItem(LAST_ANALYSIS_KEY, JSON.stringify({id: result.id, fileName: file.name}));
    } catch { /* The analysis still works without browser storage. */ }
  }

  async openEvidence(caseId: string, dialog: HTMLDialogElement, sourceOrder?: number) {
    const run = this.result();
    if (!run) return;
    this.detail.set(null);
    this.highlightedEvent.set(sourceOrder);
    this.caseError.set('');
    this.caseLoading.set(true);
    dialog.showModal();
    try { this.detail.set(await readCase(run.id, caseId)); }
    catch (error) { this.caseError.set(this.message(error)); }
    finally { this.caseLoading.set(false); }
  }

  private message(error: unknown) {
    return error instanceof Error ? error.message : 'No se pudo completar la operación.';
  }
}
