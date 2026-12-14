import { Component, computed, input, signal } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import { runSimulation, SimulationReport, Variant } from './api';

@Component({
  selector: 'pm-simulation',
  imports: [ButtonModule],
  templateUrl: './simulation.html',
})
export class Simulation {
  readonly analysisId = input.required<string>();
  readonly variants = input.required<Variant[]>();
  readonly source = signal('');
  readonly target = signal('');
  readonly count = signal('');
  readonly maxCases = computed(() => this.source() === '' ? 0 : this.variants()[Number(this.source())]?.frequency ?? 0);
  readonly validCount = computed(() => {
    const count = Number(this.count());
    return this.count() !== '' && Number.isInteger(count) && count >= 0 && count <= this.maxCases();
  });
  readonly busy = signal(false);
  readonly error = signal('');
  readonly report = signal<SimulationReport | null>(null);
  private readonly number = new Intl.NumberFormat('es-PE', {minimumFractionDigits: 2, maximumFractionDigits: 2});

  canRun() {
    return this.source() !== '' && this.target() !== '' && this.source() !== this.target() && this.validCount();
  }

  update(field: 'source' | 'target' | 'count', value: string) {
    this[field].set(value);
    this.report.set(null);
    this.error.set('');
  }

  hours(seconds: number) { return this.number.format(seconds / 3600) + ' h'; }

  delta(report: SimulationReport) {
    if (!Math.round(report.deltaSeconds * 1000)) return 'Sin cambio';
    const direction = report.deltaSeconds < 0 ? 'menos' : 'más';
    const percent = report.deltaPercent === null
      ? '' : ' (' + this.number.format(Math.abs(report.deltaPercent)) + '%)';
    return this.hours(Math.abs(report.deltaSeconds)) + ' ' + direction + percent;
  }

  async run() {
    if (this.busy() || !this.canRun()) return;
    const id = this.analysisId();
    this.busy.set(true);
    this.error.set('');
    try {
      const result = await runSimulation(id, Number(this.source()), Number(this.target()), Number(this.count()));
      if (result.analysisId === this.analysisId()) this.report.set(result);
    } catch (error) {
      this.error.set(error instanceof Error ? error.message : 'No se pudo calcular el escenario.');
    } finally {
      this.busy.set(false);
    }
  }
}
